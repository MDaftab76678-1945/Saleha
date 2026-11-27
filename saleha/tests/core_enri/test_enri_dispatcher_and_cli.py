"""Tests for ENRI multi-capability dispatcher, real execution wiring, and CLI."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri import ENRICognitiveDispatcher
from saleha.core.identity.digital_dna import DNAStore


def test_dispatcher_handles_multiple_capabilities(tmp_path: Path) -> None:
    core_dir = tmp_path / "saleha" / "core"
    core_dir.mkdir(parents=True)
    sample_py = core_dir / "topology_engine.py"
    sample_py.write_text(
        "class TopologyEngine:\n    def measure(self) -> float:\n        return 1.0\n",
        encoding="utf-8",
    )

    dispatcher = ENRICognitiveDispatcher(hdc_path=tmp_path / "hdc.json", repo_root=tmp_path)

    res_research = dispatcher.dispatch(
        "research topology engine",
        context={"execute_research": True, "repo_root": str(tmp_path)},
    )
    assert res_research.capability == "research_discovery"
    assert res_research.research_report is not None
    assert res_research.research_report.verified_claim_count >= 1

    # Twin-gated Digital DNA evolution via architecture_design capability
    dna_root = tmp_path / "dna_store"
    store = DNAStore(dna_root)
    store.genesis()
    workspace = tmp_path / "ws"
    workspace.mkdir()
    res_arch = dispatcher.dispatch(
        "design Digital DNA schema evolution",
        context={
            "dna_store_root": str(dna_root),
            "dna_patch": {"persona": {"name": "Saleha-ENRI"}},
            "dna_workspace": str(workspace),
            "dna_check_cmd": [sys.executable, "-c", "print('ok')"],
        },
    )
    assert res_arch.capability == "architecture_design"
    assert res_arch.evolution_result is not None
    assert res_arch.evolution_result.did_run is True
    assert res_arch.evolution_result.promoted is True

    res_dist = dispatcher.dispatch(
        "run consensus across octopus swarm",
        octopus_evidence={
            "candidate_count": 2,
            "blast_radius": 0.1,
            "formal_verified": True,
            "memory_trace_ok": True,
            "kuramoto_r": 0.9,
            "realities_converged": 4,
            "vulnerabilities_detected": 0,
            "rtl_synthesized": True,
        },
    )
    assert res_dist.capability == "distributed_reasoning"
    assert res_dist.consensus is not None
    assert res_dist.consensus.central_decision == "UNIFIED_CONSENSUS_REACHED"


def test_enri_cli_commands() -> None:
    runner = CliRunner()

    status_res = runner.invoke(cli, ["enri", "status"])
    assert status_res.exit_code == 0
    assert "ENRI Core v0.1" in status_res.output

    bench_res = runner.invoke(cli, ["enri", "bench", "--json"])
    assert bench_res.exit_code == 0
    data = json.loads(bench_res.output)
    assert len(data) == 13
    assert all(row["enri_outperforms"] is True for row in data)

    disp_res = runner.invoke(cli, ["enri", "dispatch", "research causal topology", "--json"])
    assert disp_res.exit_code == 0
    disp_data = json.loads(disp_res.output)
    assert disp_data["capability"] == "research_discovery"


def test_enri_cli_distill_and_evolve_code(tmp_path: Path) -> None:
    from saleha.core.memory.hdc_memory import HDCMemoryStore

    hdc_path = tmp_path / "hdc.json"
    hdc = HDCMemoryStore(storage_path=hdc_path)
    hdc.store_pattern("off by one", "use range(n)")
    out_jsonl = tmp_path / "out.jsonl"

    runner = CliRunner()
    distill_res = runner.invoke(
        cli,
        ["enri", "distill", "--hdc-path", str(hdc_path), "--out", str(out_jsonl), "--json"],
    )
    assert distill_res.exit_code == 0
    d_data = json.loads(distill_res.output)
    assert d_data["exported_count"] == 1
    assert d_data["weights_updated"] is False

    ws = tmp_path / "ws"
    ws.mkdir()
    target = ws / "mod.py"
    target.write_text("def mul(a, b):\n    return a + b\n", encoding="utf-8")
    (ws / "test_mod.py").write_text(
        "from mod import mul\n\ndef test_mul():\n    assert mul(3, 4) == 12\n",
        encoding="utf-8",
    )
    cand = tmp_path / "cand.py"
    cand.write_text("def mul(a, b):\n    return a * b\n", encoding="utf-8")

    evo_res = runner.invoke(
        cli,
        [
            "enri",
            "evolve-code",
            str(target),
            "--candidate-file",
            str(cand),
            "--workspace",
            str(ws),
            "--json",
        ],
    )
    assert evo_res.exit_code == 0
    e_data = json.loads(evo_res.output)
    assert e_data["applied"] is True
    assert "return a * b" in target.read_text(encoding="utf-8")
