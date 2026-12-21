"""Ground-truth tests for research modules that previously carried fabricated claims."""

from __future__ import annotations

import math
import platform
import re

import pytest

from saleha.core.research.doom_vault import DoomVaultFinTech
from saleha.core.research.hardened_rtl_engine import HardenedRTLEngine
from saleha.core.research.interaction_net_engine import LafontInteractionEngine
from saleha.core.research.omni_arena_engine import (
    AgenticIndexEvaluator,
    VideoArenaModule,
    VoiceArenaModule,
)
from saleha.core.research.project_genesis import (
    ModelArchitectureType,
    ProjectGenesisSimulator,
)
from saleha.core.research.saleha_economy import (
    SalehaAgentEconomy,
    verify_python_ast,
)
from saleha.core.research.sheaf_consensus import SheafCohomologyConsensus
from saleha.core.research.unimax_bridge import (
    UnimaxSiliconBridge,
    UnimaxV3SuperScalarEngine,
)
from saleha.core.research.webgpu_accelerator import WebGPUAccelerator


class TestUnimaxStatevector:
    def test_large_register_is_rejected_instead_of_faked(self) -> None:
        with pytest.raises(ValueError, match="between 1 and 12"):
            UnimaxSiliconBridge(num_qubits=64)
        with pytest.raises(ValueError):
            UnimaxSiliconBridge(num_qubits=0)

    def test_bell_state_has_real_entangled_correlations(self) -> None:
        bridge = UnimaxSiliconBridge(num_qubits=2)
        bridge.apply_quantum_gate(0, "H")
        bridge.apply_cnot(0, 1)
        q0 = bridge.measure_quantum_state(0)
        q1 = bridge.measure_quantum_state(1)
        assert q0.measured_probability_1 == pytest.approx(0.5)
        assert q1.measured_probability_1 == pytest.approx(0.5)
        assert q0.fidelity_score == pytest.approx(1.0)
        assert q0.superposition_active is True
        # Only |00> and |11> amplitudes are non-zero.
        assert abs(bridge.state[0]) == pytest.approx(1 / math.sqrt(2))
        assert abs(bridge.state[3]) == pytest.approx(1 / math.sqrt(2))
        assert abs(bridge.state[1]) < 1e-12
        assert abs(bridge.state[2]) < 1e-12

    def test_single_qubit_gates_and_rejections(self) -> None:
        bridge = UnimaxSiliconBridge(num_qubits=1)
        bridge.apply_quantum_gate(0, "H")
        assert bridge.measure_quantum_state(0).measured_probability_1 == pytest.approx(0.5)
        bridge.apply_quantum_gate(0, "H")
        assert bridge.measure_quantum_state(0).measured_probability_1 == pytest.approx(0.0)
        bridge.apply_quantum_gate(0, "X")
        assert bridge.measure_quantum_state(0).measured_probability_1 == pytest.approx(1.0)
        bridge.apply_quantum_gate(0, "S")
        bridge.apply_quantum_gate(0, "T")
        assert bridge.measure_quantum_state(0).measured_probability_1 == pytest.approx(1.0)
        bridge.apply_quantum_gate(0, "Y")
        assert bridge.measure_quantum_state(0).measured_probability_1 == pytest.approx(0.0)
        assert bridge.gate_counter == 6
        with pytest.raises(ValueError, match="Unsupported gate"):
            bridge.apply_quantum_gate(0, "CNOT")
        with pytest.raises(ValueError, match="out of range"):
            bridge.apply_quantum_gate(1, "H")
        with pytest.raises(ValueError, match="different qubits"):
            bridge.apply_cnot(0, 0)

    def test_zeroize_resets_state_and_reports_landauer_energy(self) -> None:
        bridge = UnimaxSiliconBridge(num_qubits=3)
        bridge.apply_quantum_gate(0, "H")
        bridge.apply_cnot(0, 2)
        state = bridge.trigger_ouroboros_zeroize()
        assert state.qubits_zeroized == 3
        assert state.zero_state_verified is True
        assert state.zeroize_latch_asserted is True
        expected_energy = 3 * bridge.BOLTZMANN_K * bridge.TEMP_KELVIN * math.log(2)
        assert state.landauer_energy_joules == pytest.approx(expected_energy)
        report = bridge.measure_quantum_state(0)
        assert report.measured_probability_1 == pytest.approx(0.0)
        assert bridge._is_zero_state() is True
        with pytest.raises(ValueError, match="clock_cycles"):
            bridge.generate_vcd_waveform_trace(clock_cycles=0)


class TestUnimaxV3:
    def test_bank_mapping_is_a_bijection_over_ring(self) -> None:
        engine = UnimaxV3SuperScalarEngine()
        seen = set()
        for address in range(engine.RING_DIMENSION):
            bank, row = engine.compute_bank_and_row(address)
            assert 0 <= bank < engine.NUM_BANKS
            assert 0 <= row < engine.ROWS_PER_BANK
            seen.add((bank, row))
        assert len(seen) == engine.RING_DIMENSION
        is_conflict_free, proof = engine.verify_conflict_free_z3()
        assert is_conflict_free is True
        assert "conflict-free" in proof.lower()

    def test_solinas_reduction_matches_reference_modulo(self) -> None:
        engine = UnimaxV3SuperScalarEngine()
        samples = [
            0,
            1,
            engine.CHANNELS[1].modulus,
            engine.CHANNELS[1].modulus + 12345,
            (1 << 120) + (1 << 61) + 7,
            -17,
        ]
        for channel in engine.CHANNELS:
            for value in samples:
                expected = value % channel.modulus
                assert engine.solinas_reduce(value, channel.channel_id) == expected
        with pytest.raises(ValueError, match="Unknown RNS channel"):
            engine.solinas_reduce(5, channel_id=99)


class TestDoomVault:
    def test_accounting_invariants_and_rejections(self) -> None:
        vault = DoomVaultFinTech(initial_cash_usd=1000.0)
        assert vault.portfolio_equity_usd() == pytest.approx(1000.0)
        order = vault.execute_paper_trade("ANIME", "BUY", 1000.0)
        assert order.status == "FILLED"
        cost = 1000.0 * vault.MOCK_PRICES["ANIME"]
        assert vault.cash_balance == pytest.approx(1000.0 - cost)
        assert vault.positions["ANIME"] == pytest.approx(1000.0)
        assert vault.portfolio_equity_usd() == pytest.approx(1000.0)
        sell = vault.execute_paper_trade("ANIME", "SELL", 500.0)
        assert sell.status == "FILLED"
        assert vault.positions["ANIME"] == pytest.approx(500.0)
        assert vault.cash_balance == pytest.approx(1000.0 - cost / 2.0)
        rejected_sell = vault.execute_paper_trade("ANIME", "SELL", 999.0)
        assert rejected_sell.status == "REJECTED_INSUFFICIENT_POSITION"
        assert vault.cash_balance == pytest.approx(1000.0 - cost / 2.0)
        rejected_buy = vault.execute_paper_trade("BTC", "BUY", 1.0)
        assert rejected_buy.status == "REJECTED_INSUFFICIENT_FUNDS"
        ids = {
            vault.execute_paper_trade("ANIME", "BUY", 1.0).order_id,
            vault.execute_paper_trade("ANIME", "BUY", 1.0).order_id,
        }
        assert len(ids) == 2
        with pytest.raises(ValueError):
            vault.execute_paper_trade("DOGE", "BUY", 1.0)
        with pytest.raises(ValueError):
            vault.execute_paper_trade("BTC", "HOLD", 1.0)
        with pytest.raises(ValueError):
            vault.execute_paper_trade("BTC", "BUY", 0.0)

    def test_whale_thresholds(self) -> None:
        vault = DoomVaultFinTech()
        assert vault.detect_whale_movement("BTC", 999_999.0).risk_level == "LOW"
        assert vault.detect_whale_movement("BTC", 1_000_000.0).risk_level == "MEDIUM"
        assert vault.detect_whale_movement("BTC", 5_000_000.0).risk_level == "HIGH"
        with pytest.raises(ValueError):
            vault.detect_whale_movement("BTC", -1.0)


class TestSalehaEconomy:
    def test_ast_verification_overrides_caller_claim(self) -> None:
        assert verify_python_ast("def ok(): return 1") is True
        assert verify_python_ast("def broken(:") is False
        assert verify_python_ast("   ") is False
        economy = SalehaAgentEconomy()
        bad_policy = economy.create_insurance_policy(
            client_address="c", agent_address="a", code="def broken(:", stake_amount=100.0
        )
        settled = economy.settle_insurance_claim(bad_policy.policy_id, is_ast_valid=True)
        assert settled.status == "PAYOUT_CLAIMED_HALLUCINATION"
        assert settled.ast_valid is False
        assert "disagreed" in settled.verification_note
        assert economy.total_slashed_saleha == pytest.approx(100.0)
        assert economy.total_released_saleha == 0.0
        good_policy = economy.create_insurance_policy(
            client_address="c", agent_address="a", code="x = 1 + 2", stake_amount=200.0
        )
        settled_good = economy.settle_insurance_claim(good_policy.policy_id, is_ast_valid=False)
        assert settled_good.status == "BOND_RELEASED_VERIFIED"
        assert settled_good.ast_valid is True
        assert economy.total_released_saleha == pytest.approx(200.0)
        with pytest.raises(ValueError, match="already settled"):
            economy.settle_insurance_claim(good_policy.policy_id)
        with pytest.raises(ValueError):
            economy.create_insurance_policy("c", "a", "x=1", stake_amount=-5.0)
        with pytest.raises(NotImplementedError):
            economy.verify_zk_reputation_proof("a", "proof")


class TestSheafConsensus:
    def test_modular_differential_and_empty_input(self) -> None:
        sheaf = SheafCohomologyConsensus()
        ok, diff, _ = sheaf.verify_cech_differential(5, 9, 4)
        assert ok is True and diff == 0
        ok, diff, _ = sheaf.verify_cech_differential(5, 9, 5)
        assert ok is False and diff == 1
        result = sheaf.verify_mesh_consensus([])
        assert result["synchronized"] is None
        assert result["status"] == "NO_TRIPLETS"
        mixed = sheaf.verify_mesh_consensus([(5, 9, 4), (2, 2, 3)])
        assert mixed["synchronized"] is False
        assert mixed["anomalous_triplet_indices"] == [1]
        with pytest.raises(ValueError):
            SheafCohomologyConsensus(prime=1)


class TestWebGPU:
    def test_unmeasured_detection_and_shader_source(self) -> None:
        accel = WebGPUAccelerator()
        report = accel.detect_hardware()
        assert report.os_name == platform.system()
        assert report.machine_arch == platform.machine()
        assert report.npu_detected is None
        assert report.webgpu_supported is None
        assert report.estimated_tokens_per_sec is None
        assert report.energy_efficiency_score is None
        shader = accel.generate_wgsl_gemm_shader(block_size=8, dimension=32)
        assert "@workgroup_size(8, 8)" in shader
        assert "array<f32>" in shader
        assert "FP16" not in shader
        assert "row >= 32u" in shader
        assert "k < 32u" in shader
        with pytest.raises(ValueError):
            accel.generate_wgsl_gemm_shader(block_size=0)
        with pytest.raises(ValueError):
            accel.generate_wgsl_gemm_shader(dimension=0)


class TestInteractionNetDepth:
    def test_depth_parameter_changes_graph_size_and_steps(self) -> None:
        small = LafontInteractionEngine()
        small.compile_duplication_benchmark(depth=1)
        assert len(small.nodes) == 6
        small_report = small.reduce_to_normal_form(max_steps=200)
        assert small_report.is_normal_form is True
        assert len(small.nodes) == 0

        large = LafontInteractionEngine()
        large.compile_duplication_benchmark(depth=3)
        assert len(large.nodes) == 18
        large_report = large.reduce_to_normal_form(max_steps=200)
        assert large_report.is_normal_form is True
        assert len(large.nodes) == 0
        assert large_report.total_steps > small_report.total_steps
        with pytest.raises(ValueError):
            LafontInteractionEngine().compile_duplication_benchmark(depth=0)


class TestProjectGenesisRealExecution:
    def test_metrics_are_computed_and_ablations_change_behavior(self) -> None:
        sim = ProjectGenesisSimulator()
        full_d = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D)
        baseline = sim.evaluate_architecture(ModelArchitectureType.CONVENTIONAL_A)
        assert full_d.tasks_evaluated == 6
        assert full_d.measured_work_ops > 0
        assert full_d.accuracy == pytest.approx(1.0)
        assert full_d.generalization == pytest.approx(1.0)
        assert full_d.robustness == pytest.approx(1.0)
        assert baseline.accuracy < full_d.accuracy
        assert baseline.fitness_score < full_d.fitness_score
        expected_fitness = (full_d.accuracy * full_d.generalization * full_d.robustness) / (
            full_d.compute_cost + sim.lambda_reg
        )
        assert full_d.fitness_score == pytest.approx(round(expected_fitness, 4))

        no_topo = sim.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_topology=True
        )
        no_field = sim.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_field=True
        )
        no_events = sim.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_events=True
        )
        assert no_topo.accuracy < full_d.accuracy
        assert no_field.robustness < full_d.robustness
        assert no_events.measured_work_ops > full_d.measured_work_ops
        assert no_events.compute_cost > full_d.compute_cost

        repeated = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D)
        assert repeated == full_d
        with pytest.raises(ValueError):
            sim.evaluate_architecture("not-an-architecture")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ProjectGenesisSimulator(lambda_reg=-1.0)


class TestHardenedRTLHonesty:
    def test_assertion_count_is_real_and_no_fake_counts(self) -> None:
        engine = HardenedRTLEngine()
        for circuit in ["async_fifo", "sync_fifo", "arbiter", "spi", "mram", "revalu"]:
            pkg = engine.synthesize_module(circuit)
            emitted = len(
                re.findall(
                    r"\bassert\s*(?:property\s*)?\(",
                    pkg.verilog_rtl + "\n" + pkg.testbench_sv,
                )
            )
            assert pkg.sva_assertions_count == emitted
            assert pkg.sva_assertions_count >= 1
            combined = pkg.verilog_rtl + "\n" + pkg.testbench_sv
            for fake in ["28/28", "80/80", "17/17", "24/24", "zero metastability"]:
                assert fake not in combined
            assert "zero Landauer heat dissipation" not in combined
            assert "SEC-DED verified" not in combined
            assert "Proven by proof" not in pkg.verilog_rtl


class TestOmniArenaHonesty:
    def test_arena_stubs_expose_no_invented_numbers(self) -> None:
        voice = VoiceArenaModule().synthesize_voice_stream("hello")
        video = VideoArenaModule().render_ui_walkthrough("scene")
        agentic = AgenticIndexEvaluator().evaluate()
        assert voice.elo_score is None and voice.naturalness_mos is None
        assert video.elo_score is None and video.fps is None
        assert agentic.overall_agentic_score is None
        assert not voice.is_measured and not video.is_measured and not agentic.is_measured
