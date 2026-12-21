"""Saleha UNIMAX Silicon Co-Simulator & Ouroboros Bridge.

Honest scope of this module:
- Quantum part: an exact complex statevector simulator for 1..12 qubits
  (up to 4096 amplitudes). A dense 64-qubit statevector needs 2^64 complex
  amplitudes and cannot be simulated on this machine, so larger registers
  are rejected with ValueError instead of being faked with per-qubit bits.
- Supported gates: single-qubit H, X, Y, Z, S, T, I and two-qubit CNOT.
- Ouroboros zeroize resets the simulated register to |0...0> and reports
  the Landauer erasure energy n * k_B * T * ln(2) for n bits. This is a
  software latch in the simulator, not a hardware kill-switch.
- VCD trace generation emits a deterministic clock/zeroize waveform.
- UnimaxV3SuperScalarEngine: RNS/Solinas modular reduction and an 8-bank
  address mapping over a 4096-word (12-bit) ring with Z3/exhaustive
  conflict-freedom verification.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, cast


@dataclass
class QuantumStateReport:
    num_qubits: int
    active_gates_applied: int
    fidelity_score: float
    superposition_active: bool
    measured_probability_1: float


@dataclass
class OuroborosContainmentState:
    qubits_zeroized: int
    landauer_energy_joules: float
    zero_state_verified: bool
    zeroize_latch_asserted: bool
    status: str


class UnimaxSiliconBridge:
    """Exact complex statevector simulator plus Landauer erase accounting."""

    BOLTZMANN_K = 1.380649e-23  # J/K
    TEMP_KELVIN = 300.0         # 300K room temp
    MAX_SIMULATED_QUBITS = 12

    _SINGLE_QUBIT_GATES: Dict[str, Tuple[complex, complex, complex, complex]] = {
        "H": (1 / math.sqrt(2), 1 / math.sqrt(2), 1 / math.sqrt(2), -1 / math.sqrt(2)),
        "X": (0j, 1 + 0j, 1 + 0j, 0j),
        "Y": (0j, -1j, 1j, 0j),
        "Z": (1 + 0j, 0j, 0j, -1 + 0j),
        "S": (1 + 0j, 0j, 0j, 1j),
        "T": (1 + 0j, 0j, 0j, complex(math.cos(math.pi / 4), math.sin(math.pi / 4))),
        "I": (1 + 0j, 0j, 0j, 1 + 0j),
    }

    def __init__(self, num_qubits: int = 8) -> None:
        if not isinstance(num_qubits, int) or isinstance(num_qubits, bool):
            raise ValueError("num_qubits must be an integer")
        if num_qubits < 1 or num_qubits > self.MAX_SIMULATED_QUBITS:
            raise ValueError(
                f"num_qubits must be between 1 and {self.MAX_SIMULATED_QUBITS}; "
                f"a dense {num_qubits}-qubit statevector needs {1 << num_qubits} "
                "amplitudes and is not simulated here"
            )
        self.num_qubits = num_qubits
        self.state: List[complex] = [0j] * (1 << num_qubits)
        self.state[0] = 1 + 0j
        self.gate_counter = 0
        self.zeroize_requested = False

    def _validate_qubit(self, qubit_id: int) -> None:
        if not isinstance(qubit_id, int) or isinstance(qubit_id, bool):
            raise ValueError("qubit_id must be an integer")
        if qubit_id < 0 or qubit_id >= self.num_qubits:
            raise ValueError(
                f"qubit_id {qubit_id} out of range for {self.num_qubits}-qubit register"
            )

    def _reset_state(self) -> None:
        self.state = [0j] * (1 << self.num_qubits)
        self.state[0] = 1 + 0j

    def apply_quantum_gate(self, qubit_id: int, gate_type: str) -> None:
        """Apply one single-qubit unitary gate to the exact statevector."""
        self._validate_qubit(qubit_id)
        gate = gate_type.upper().strip()
        matrix = self._SINGLE_QUBIT_GATES.get(gate)
        if matrix is None:
            raise ValueError(
                f"Unsupported gate '{gate_type}'; supported gates: "
                + ", ".join(sorted(self._SINGLE_QUBIT_GATES))
            )
        m00, m01, m10, m11 = matrix
        step = 1 << qubit_id
        state = self.state
        for base in range(0, len(state), step * 2):
            for offset in range(step):
                i0 = base + offset
                i1 = i0 + step
                a0 = state[i0]
                a1 = state[i1]
                state[i0] = m00 * a0 + m01 * a1
                state[i1] = m10 * a0 + m11 * a1
        self.gate_counter += 1
        self.zeroize_requested = False

    def apply_cnot(self, control: int, target: int) -> None:
        """Apply a two-qubit CNOT (control, target) on the exact statevector."""
        self._validate_qubit(control)
        self._validate_qubit(target)
        if control == target:
            raise ValueError("CNOT control and target must be different qubits")
        control_mask = 1 << control
        target_mask = 1 << target
        state = self.state
        for index in range(len(state)):
            if (index & control_mask) and not (index & target_mask):
                paired = index | target_mask
                state[index], state[paired] = state[paired], state[index]
        self.gate_counter += 1
        self.zeroize_requested = False

    def measure_quantum_state(self, qubit_id: int = 0) -> QuantumStateReport:
        """Compute exact Born-rule marginal probability P(1) for one qubit.

        This reports amplitudes without stochastic collapse, so repeated calls
        return the same distribution.
        """
        self._validate_qubit(qubit_id)
        bit = 1 << qubit_id
        prob_1 = 0.0
        norm_sq = 0.0
        for index, amplitude in enumerate(self.state):
            weight = abs(amplitude) ** 2
            norm_sq += weight
            if index & bit:
                prob_1 += weight
        clamped_prob_1 = min(1.0, max(0.0, prob_1))
        superposition = 1e-9 < clamped_prob_1 < 1.0 - 1e-9
        return QuantumStateReport(
            num_qubits=self.num_qubits,
            active_gates_applied=self.gate_counter,
            fidelity_score=round(norm_sq, 6),
            superposition_active=superposition,
            measured_probability_1=round(clamped_prob_1, 6),
        )

    def _is_zero_state(self) -> bool:
        target_len = 1 << self.num_qubits
        if len(self.state) != target_len:
            return False
        return abs(self.state[0] - (1 + 0j)) < 1e-12 and all(
            abs(amplitude) < 1e-12 for amplitude in self.state[1:]
        )

    def generate_vcd_waveform_trace(self, clock_cycles: int = 8) -> str:
        if not isinstance(clock_cycles, int) or isinstance(clock_cycles, bool) or clock_cycles < 1:
            raise ValueError("clock_cycles must be a positive integer")
        vcd_lines = [
            "$date today $end",
            "$version Saleha UNIMAX RTL Engine $end",
            "$timescale 1ns $end",
            "$scope module unimax_top $end",
            "$var wire 1 ! clk $end",
            "$var wire 1 \" ouroboros_zeroize_req $end",
            "$var wire 1 # mram_enable $end",
            "$var wire 1 $ rev_alu_done $end",
            "$upscope $end",
            "$enddefinitions $end",
            "$dumpvars",
            "0!", "0\"", "1#", "0$",
            "$end",
        ]
        for c in range(1, clock_cycles + 1):
            time_ns = c * 10
            vcd_lines.append(f"#{time_ns}")
            vcd_lines.append("1!" if c % 2 != 0 else "0!")
            if c >= 5 and self.zeroize_requested:
                vcd_lines.append("1\"")
                vcd_lines.append("0#")
        return "\n".join(vcd_lines)

    def trigger_ouroboros_zeroize(self) -> OuroborosContainmentState:
        """Reset the simulated register and report real erasure energy."""
        self._reset_state()
        self.zeroize_requested = True
        landauer_joules = (
            self.num_qubits
            * self.BOLTZMANN_K
            * self.TEMP_KELVIN
            * math.log(2)
        )
        return OuroborosContainmentState(
            qubits_zeroized=self.num_qubits,
            landauer_energy_joules=landauer_joules,
            zero_state_verified=self._is_zero_state(),
            zeroize_latch_asserted=True,
            status=(
                f"SOFTWARE_ZEROIZE: {self.num_qubits} qubits reset to |0...0>; "
                f"Landauer lower bound {landauer_joules:.3e} J at {self.TEMP_KELVIN:.0f} K"
            ),
        )


@dataclass
class RNSNTTChannel:
    channel_id: int
    name: str
    modulus: int
    solinas_k: Optional[int] = None
    bit_width: int = 64


@dataclass
class UNIMAXV3PipelineReport:
    channels: List[Dict[str, Any]]
    conflict_free_verified: bool
    num_banks: int
    parallel_lanes: int
    ring_dimension: int
    formal_proof: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channels": self.channels,
            "conflict_free_verified": self.conflict_free_verified,
            "num_banks": self.num_banks,
            "parallel_lanes": self.parallel_lanes,
            "ring_dimension": self.ring_dimension,
            "formal_proof": self.formal_proof,
        }


class UnimaxV3SuperScalarEngine:
    """RNS-NTT modular arithmetic and 8-bank address bijection."""

    CHANNELS: List[RNSNTTChannel] = [
        RNSNTTChannel(0, "ML-DSA-Dilithium", 8380417, solinas_k=None, bit_width=23),
        RNSNTTChannel(1, "Solinas-k17", (1 << 61) - (1 << 17) + 1, solinas_k=17, bit_width=61),
        RNSNTTChannel(2, "Solinas-k21", (1 << 61) - (1 << 21) + 1, solinas_k=21, bit_width=61),
        RNSNTTChannel(3, "Solinas-k23", (1 << 61) - (1 << 23) + 1, solinas_k=23, bit_width=61),
    ]

    ADDRESS_BITS = 12
    RING_DIMENSION = 1 << ADDRESS_BITS  # 4096 words
    NUM_BANKS = 8
    ROWS_PER_BANK = RING_DIMENSION // NUM_BANKS
    PARALLEL_LANES = 4

    def __init__(self) -> None:
        self.verified_cache: Optional[bool] = None

    @classmethod
    def compute_bank_and_row(cls, address: int) -> Tuple[int, int]:
        """Map a 12-bit word address to (bank_id, row_id).

        bank_id = { XOR of address bits 2..11, bit1, bit0 }
        row_id  = address bits 11..3
        """
        if not isinstance(address, int) or isinstance(address, bool):
            raise ValueError("address must be an integer")
        addr = address & (cls.RING_DIMENSION - 1)
        parity = 0
        for bit_index in range(2, cls.ADDRESS_BITS):
            parity ^= (addr >> bit_index) & 1
        bank_id = (parity << 2) | (addr & 0x03)
        row_id = addr >> 3
        return bank_id, row_id

    def solinas_reduce(self, value: int, channel_id: int = 1) -> int:
        """Reduce an integer modulo a channel prime and return canonical residue."""
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("value must be an integer")
        if channel_id == 0:
            return value % self.CHANNELS[0].modulus

        ch = next((c for c in self.CHANNELS if c.channel_id == channel_id), None)
        if ch is None:
            raise ValueError(f"Unknown RNS channel_id {channel_id}")
        k = ch.solinas_k or 17
        modulus = ch.modulus
        val = value
        shift_factor = (1 << k) - 1
        while val >= modulus:
            low = val & ((1 << 61) - 1)
            high = val >> 61
            if high == 0:
                return val % modulus
            val = low + high * shift_factor
        return val % modulus

    def verify_conflict_free_z3(self) -> Tuple[bool, str]:
        """Verify no two addresses differing in one bit map to the same bank."""
        if self.verified_cache is not None:
            return self.verified_cache, "Proven conflict-free for all single-bit address differences (cached)"

        try:
            import z3
        except ImportError:
            for bit in range(self.ADDRESS_BITS):
                for addr in range(self.RING_DIMENSION):
                    if addr & (1 << bit):
                        continue
                    paired = addr | (1 << bit)
                    bank_a, _ = self.compute_bank_and_row(addr)
                    bank_b, _ = self.compute_bank_and_row(paired)
                    if bank_a == bank_b:
                        self.verified_cache = False
                        return False, f"Bank conflict at address {addr} bit {bit}"
            self.verified_cache = True
            return True, (
                f"Proven conflict-free via exhaustive check of {self.RING_DIMENSION} "
                "addresses across 12 single-bit pairs"
            )

        solver = z3.Solver()
        addr = z3.BitVec("addr", self.ADDRESS_BITS)
        diff = z3.BitVec("diff", self.ADDRESS_BITS)
        solver.add(z3.Or([diff == (1 << bit) for bit in range(self.ADDRESS_BITS)]))
        paired_addr = addr ^ diff

        def z3_bank(value: Any) -> Any:
            parity: Any = cast(Any, z3.Extract(2, 2, value))
            for bit in range(3, self.ADDRESS_BITS):
                parity = parity ^ cast(Any, z3.Extract(bit, bit, value))
            return z3.Concat(parity, z3.Extract(1, 0, value))

        solver.add(z3_bank(addr) == z3_bank(paired_addr))
        check_result = solver.check()
        if check_result == z3.unsat:
            self.verified_cache = True
            return True, (
                "Proven conflict-free: Z3 SMT solver returned unsat for any "
                "single-bit address pair sharing a bank."
            )
        self.verified_cache = False
        return False, f"Z3 SMT check returned {check_result}"

    def get_pipeline_report(self) -> UNIMAXV3PipelineReport:
        is_conflict_free, proof = self.verify_conflict_free_z3()
        return UNIMAXV3PipelineReport(
            channels=[
                {
                    "channel_id": c.channel_id,
                    "name": c.name,
                    "modulus_hex": hex(c.modulus),
                    "bit_width": c.bit_width,
                    "solinas_k": c.solinas_k,
                }
                for c in self.CHANNELS
            ],
            conflict_free_verified=is_conflict_free,
            num_banks=self.NUM_BANKS,
            parallel_lanes=self.PARALLEL_LANES,
            ring_dimension=self.RING_DIMENSION,
            formal_proof=proof,
        )


unimax_bridge_engine = UnimaxSiliconBridge()
unimax_v3_engine = UnimaxV3SuperScalarEngine()
