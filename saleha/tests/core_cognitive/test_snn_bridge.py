"""
Unit and Integration Tests for Saleha Spiking Neural Network (SNN) Bridge.

Validates:
1. Native C++23 AVX2 SIMD `saleha_snn.dll` detection and C-ABI symbols.
2. Leaky Integrate-and-Fire (LIF) threshold, decay, and refractory dynamics.
3. Multi-timestep temporal sequence forward pass and firing rate normalization.
4. Exact numerical parity between C++23 native SIMD engine and Python fallback.
5. High-throughput neuromorphic spike processing performance.
"""

from __future__ import annotations

import time
from typing import List

import pytest

from saleha.core.cognitive.snn_bridge import (
    SNNBridge,
    is_native_snn_available,
)


def test_native_snn_detection() -> None:
    """Verifies that the compiled C++23 saleha_snn.dll is detected and loaded."""
    available = is_native_snn_available()
    assert isinstance(available, bool)
    with SNNBridge(neuron_count=32) as snn:
        assert snn.neuron_count() == 32
        assert snn.is_native is True


@pytest.mark.parametrize("force_fallback", [False, True])
def test_lif_step_spike_dynamics(force_fallback: bool) -> None:
    """Tests subthreshold integration and suprathreshold spike generation."""
    with SNNBridge(
        neuron_count=8,
        threshold=1.0,
        decay=0.9,
        reset=1.0,
        force_fallback=force_fallback,
    ) as snn:
        if force_fallback:
            assert snn.is_native is False

        # Subthreshold input (0.5 < 1.0) -> No spikes
        spikes1 = snn.step([0.5] * 8)
        assert spikes1 == [0] * 8

        # Second step: 0.5 * 0.9 + 0.6 = 1.05 >= 1.0 -> Spikes fire!
        spikes2 = snn.step([0.6] * 8)
        assert spikes2 == [1] * 8


@pytest.mark.parametrize("force_fallback", [False, True])
def test_lif_temporal_forward_pass(force_fallback: bool) -> None:
    """Tests multi-timestep forward pass returning normalized firing rates."""
    neurons = 16
    timesteps = 10
    # Inputs: alternating neurons receive strong (1.5) vs weak (0.1) currents
    step_input = [1.5 if i % 2 == 0 else 0.1 for i in range(neurons)]
    sequence = step_input * timesteps

    with SNNBridge(
        neuron_count=neurons,
        threshold=1.0,
        decay=0.8,
        reset=1.0,
        force_fallback=force_fallback,
    ) as snn:
        rates = snn.forward(sequence, timesteps=timesteps)
        assert len(rates) == neurons

        for i in range(neurons):
            if i % 2 == 0:
                assert rates[i] > 0.0, f"Expected active firing on neuron {i}"
            else:
                assert rates[i] == 0.0, f"Expected silence on subthreshold neuron {i}"


def test_parity_between_native_and_fallback() -> None:
    """Verifies that native C++23 AVX2 and Python fallback compute identical spike trains."""
    neurons = 32
    timesteps = 8
    # Pseudo-random float sequence
    seq: List[float] = [float((i * 17 + 3) % 20) / 10.0 for i in range(neurons * timesteps)]

    with SNNBridge(neuron_count=neurons, threshold=1.0, decay=0.85, reset=1.0, force_fallback=False) as native_snn:
        native_rates = native_snn.forward(seq, timesteps=timesteps)

    with SNNBridge(neuron_count=neurons, threshold=1.0, decay=0.85, reset=1.0, force_fallback=True) as fallback_snn:
        fallback_rates = fallback_snn.forward(seq, timesteps=timesteps)

    assert len(native_rates) == len(fallback_rates)
    for n_rate, f_rate in zip(native_rates, fallback_rates, strict=True):
        assert abs(n_rate - f_rate) < 1e-4, f"Parity mismatch: native={n_rate}, fallback={f_rate}"


def test_snn_high_throughput_benchmark() -> None:
    """Benchmarks hardware acceleration throughput on 1,024 neurons x 100 timesteps."""
    neurons = 1024
    timesteps = 100
    total_neuron_steps = neurons * timesteps
    seq = [0.8] * total_neuron_steps

    with SNNBridge(neuron_count=neurons) as snn:
        start_t = time.perf_counter()
        rates = snn.forward(seq, timesteps=timesteps)
        duration = time.perf_counter() - start_t

        throughput = total_neuron_steps / max(1e-6, duration)
        print(f"\n[{'Native AVX2' if snn.is_native else 'Fallback'}] Processed {total_neuron_steps:,} neuron-steps in {duration*1000:.2f}ms ({throughput:,.0f} steps/sec)")
        assert len(rates) == neurons
