"""
Tests for Omni-Scale ASI Engine (Mamba-3 SSM, AKOrN Phase Synchronizer, Tropical Router, Bedrock Verifier).
"""

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.cognitive.omni_scale_asi_engine import (
    AKOrNPhaseSynchronizer,
    BedrockConfluenceVerifier,
    Mamba3ComplexSSM,
    OmniScaleASIEngine,
    TropicalSemiringRouter,
)


def test_mamba3_complex_ssm_decay_and_energy():
    ssm = Mamba3ComplexSSM(d_model=16, state_dim=8, seed=42)
    assert ssm.hidden_state == [0.0] * 8
    assert ssm.step_count == 0

    x1 = [0.1 * i for i in range(16)]
    hidden1, state1 = ssm.forward_step(x1)

    assert len(hidden1) == 8
    assert state1.step_count == 1
    assert 0.0 < state1.decay_rate < 1.0
    assert state1.energy >= 0.0

    # Second step accumulates memory
    x2 = [-0.05 * i for i in range(16)]
    hidden2, state2 = ssm.forward_step(x2)
    assert state2.step_count == 2
    assert hidden2 != [0.0] * 8

    # Reset
    ssm.reset()
    assert ssm.hidden_state == [0.0] * 8
    assert ssm.step_count == 0


def test_akorn_phase_synchronizer_skew_symmetry_and_coherence():
    # 4 oscillators with osc_dim=4 => d_model = 16
    sync = AKOrNPhaseSynchronizer(n_oscillators=4, osc_dim=4, seed=42)

    # Invariant: Omega must be strictly skew-symmetric: Omega^T = -Omega
    dim = sync.osc_dim
    for i in range(dim):
        assert abs(sync.omega[i][i]) < 1e-12  # Diagonal must be 0
        for j in range(dim):
            assert abs(sync.omega[i][j] + sync.omega[j][i]) < 1e-12

    # Run synchronization
    state_vec = [0.25 * (i % 4) for i in range(16)]
    synced, report = sync.synchronize(state_vec, coupling_strength=0.1)

    assert len(synced) == 16
    assert 0.0 <= report.order_parameter_r <= 1.0
    assert report.total_oscillators == 4
    assert report.status in ("PHASE_LOCKED", "METASTABLE_COUPLED", "DESYNCHRONIZED")


def test_tropical_semiring_router_zero_multipliers():
    router = TropicalSemiringRouter(d_in=4, d_out=3, seed=42)
    x = [1.0, 2.0, -1.0, 0.5]
    y = router.route(x)

    assert len(y) == 3
    # Check manual piecewise max
    for j in range(3):
        expected_max = max(x[i] + router.tropical_w[i][j] for i in range(4))
        assert abs(y[j] - expected_max) < 1e-9


def test_bedrock_confluence_verifier():
    before = [0.25, 0.25, 0.25, 0.25]
    after = [0.25, 0.25, 0.25, 0.25]
    rep = BedrockConfluenceVerifier.verify(before, after)
    assert rep.is_confluent is True
    assert rep.is_reversible is True
    assert rep.entropy_delta < 1e-6
    assert rep.status == "CONFLUENT_AND_REVERSIBLE"


def test_omni_scale_asi_engine_end_to_end():
    engine = OmniScaleASIEngine(d_model=16, state_dim=8, osc_dim=4, seed=2026)

    input_vec = [0.1 * (i + 1) for i in range(16)]
    out = engine.forward(input_vec)

    assert len(out.omni_latent_output) == 16
    assert 0.0 <= out.kuramoto_coherence_r <= 1.0
    assert out.step_count == 1
    assert out.ssm_memory_energy >= 0.0
    assert out.bedrock_execution_status in ("CONFLUENT_AND_REVERSIBLE", "DISSIPATIVE_TRANSITION")


def test_frontier_omni_cli():
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "omni", "--steps", "3", "--d-model", "16", "--state-dim", "8"])
    assert result.exit_code == 0
    assert "Omni-Scale Unified ASI Engine" in result.output
    assert "Step" in result.output


def test_frontier_omni_cli_json():
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "omni", "--steps", "2", "--d-model", "16", "--state-dim", "8", "--json"])
    assert result.exit_code == 0
    assert '"steps": 2' in result.output
    assert '"results"' in result.output

