"""
Saleha Spiking Neural Network (SNN) Native Bridge.

Direct C-ABI bindings to C++23 AVX2/AVX-512 SIMD Leaky Integrate-and-Fire (LIF)
neuromorphic simulation engine (`saleha_snn.dll`).
Includes an automatic pure-Python / NumPy fallback for cross-platform portability.
"""

from __future__ import annotations

import contextlib
import ctypes
from pathlib import Path
import threading
from typing import List, Optional, Sequence, Union

# Native C++23 SIMD SNN DLL dynamic loader
_SNN_DLL: Optional[ctypes.CDLL] = None
_DLL_TRIED: bool = False
_DLL_LOCK = threading.Lock()


def get_native_snn_dll() -> Optional[ctypes.CDLL]:
    """Dynamically loads native C++23 SIMD-accelerated SNN DLL if built."""
    global _SNN_DLL, _DLL_TRIED
    with _DLL_LOCK:
        if _DLL_TRIED:
            return _SNN_DLL
        _DLL_TRIED = True
        try:
            repo_root = Path(__file__).resolve().parents[3]
            dll_candidates = [
                repo_root / "rust" / "cpp-native" / "build" / "Release" / "saleha_snn.dll",
                repo_root / "rust" / "cpp-native" / "build" / "saleha_snn.dll",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_snn.so",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_snn.dylib",
            ]
            for p in dll_candidates:
                if not p.exists():
                    continue
                loaded = ctypes.CDLL(str(p))
                loaded.snn_create.argtypes = [
                    ctypes.c_size_t,
                    ctypes.c_float,
                    ctypes.c_float,
                    ctypes.c_float,
                    ctypes.c_float,
                ]
                loaded.snn_create.restype = ctypes.c_void_p

                loaded.snn_destroy.argtypes = [ctypes.c_void_p]
                loaded.snn_destroy.restype = None

                loaded.snn_step.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.POINTER(ctypes.c_uint8),
                ]
                loaded.snn_step.restype = ctypes.c_int32

                loaded.snn_forward.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_float),
                ]
                loaded.snn_forward.restype = ctypes.c_int32

                loaded.snn_reset.argtypes = [ctypes.c_void_p]
                loaded.snn_reset.restype = None

                loaded.snn_neuron_count.argtypes = [ctypes.c_void_p]
                loaded.snn_neuron_count.restype = ctypes.c_size_t

                _SNN_DLL = loaded
                break
        except Exception:
            _SNN_DLL = None
        return _SNN_DLL


def is_native_snn_available() -> bool:
    """Returns True if the native C++23 SIMD SNN engine DLL is loaded."""
    return get_native_snn_dll() is not None


class SNNBridge:
    """
    Leaky Integrate-and-Fire (LIF) Spiking Neural Network Engine.

    Simulates neuromorphic spike trains with AVX2 SIMD parallelization in C++23,
    with an automatic scalar Python fallback if the native library is unbuilt.
    """

    def __init__(
        self,
        neuron_count: int,
        threshold: float = 1.0,
        decay: float = 0.9,
        reset: float = 0.0,
        refractory_ms: float = 2.0,
        force_fallback: bool = False,
    ) -> None:
        self.count = max(1, neuron_count)
        self.threshold = float(threshold)
        self.decay = float(decay)
        self.reset_val = float(reset)
        self.refractory_ms = float(refractory_ms)

        self._handle: Optional[ctypes.c_void_p] = None
        self._dll: Optional[ctypes.CDLL] = None
        self._is_closed: bool = False

        # Fallback state
        self._membrane: List[float] = [0.0] * self.count
        self._firing_counts: List[float] = [0.0] * self.count

        if not force_fallback:
            self._dll = get_native_snn_dll()

        if self._dll is not None:
            self._handle = self._dll.snn_create(
                ctypes.c_size_t(self.count),
                ctypes.c_float(self.threshold),
                ctypes.c_float(self.decay),
                ctypes.c_float(self.reset_val),
                ctypes.c_float(self.refractory_ms),
            )

    @property
    def is_native(self) -> bool:
        """Returns True if running via native C++23 AVX2 SIMD DLL."""
        return self._handle is not None

    def neuron_count(self) -> int:
        """Returns the number of neurons in this layer."""
        if self._handle is not None and self._dll is not None:
            return self._dll.snn_neuron_count(self._handle)
        return self.count

    def step(self, input_current: Sequence[float]) -> List[int]:
        """
        Advances the simulation by 1 timestep given input currents.

        Returns binary spike list: 1 if spiked, 0 otherwise.
        """
        if self._is_closed:
            raise RuntimeError("SNN engine is closed")
        if len(input_current) < self.count:
            raise ValueError(f"Input size ({len(input_current)}) must match neuron count ({self.count})")

        if self._handle is not None and self._dll is not None:
            in_arr = (ctypes.c_float * self.count)(*input_current[:self.count])
            out_spikes = (ctypes.c_uint8 * self.count)()
            code = self._dll.snn_step(self._handle, in_arr, out_spikes)
            if code == 0:
                return list(out_spikes)

        # Fallback scalar simulation
        spikes: List[int] = [0] * self.count
        for i in range(self.count):
            self._membrane[i] = self._membrane[i] * self.decay + float(input_current[i])
            if self._membrane[i] >= self.threshold:
                spikes[i] = 1
                self._firing_counts[i] += 1.0
                self._membrane[i] -= self.reset_val
        return spikes

    def forward(self, input_sequence: Sequence[float], timesteps: int) -> List[float]:
        """
        Processes a temporal sequence across T timesteps and returns firing rates.

        `input_sequence` length must be >= neuron_count * timesteps.
        """
        if self._is_closed:
            raise RuntimeError("SNN engine is closed")
        t = max(1, timesteps)
        total_len = self.count * t
        if len(input_sequence) < total_len:
            raise ValueError(f"Input sequence length ({len(input_sequence)}) < required ({total_len})")

        if self._handle is not None and self._dll is not None:
            in_arr = (ctypes.c_float * total_len)(*input_sequence[:total_len])
            out_rates = (ctypes.c_float * self.count)()
            code = self._dll.snn_forward(self._handle, in_arr, ctypes.c_size_t(t), out_rates)
            if code == 0:
                return list(out_rates)

        # Fallback simulation
        self._firing_counts = [0.0] * self.count
        for step_idx in range(t):
            offset = step_idx * self.count
            sub_input = input_sequence[offset:offset + self.count]
            self.step(sub_input)

        inv_t = 1.0 / float(t)
        return [c * inv_t for c in self._firing_counts]

    def reset(self) -> None:
        """Resets all membrane potentials and firing accumulators to zero."""
        if self._handle is not None and self._dll is not None:
            self._dll.snn_reset(self._handle)
        self._membrane = [0.0] * self.count
        self._firing_counts = [0.0] * self.count

    def destroy(self) -> None:
        """Releases the native C++ SNN layer handle."""
        if self._is_closed:
            return
        self._is_closed = True
        if self._handle is not None and self._dll is not None:
            with contextlib.suppress(Exception):
                self._dll.snn_destroy(self._handle)
            self._handle = None

    def __enter__(self) -> SNNBridge:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.destroy()

    def __del__(self) -> None:
        self.destroy()
