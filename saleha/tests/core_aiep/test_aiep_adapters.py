"""Ground-truth tests for live AIEP CognitiveEngine adapters and IntegratedAIEPPipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from saleha.core.aiep import (
    ASTStaticEngine,
    CapabilityGenomeEngine,
    CognitiveRequest,
    FormalSMTEngine,
    IntegratedAIEPPipeline,
)
from saleha.core.rsi.problem_state import EpistemicStatus, ProblemState
from saleha.core.rsi.ucis_substrate import CapabilityGene, CapabilityGenome
from saleha.core.verification.formal_smt_verifier import Z3_AVAILABLE


def test_ast_static_engine_allows_safe_and_blocks_eval() -> None:
    eng = ASTStaticEngine()
    safe_req = CognitiveRequest(
        "r1",
        "inspect code",
        {"code", "security"},
        payload={"code": "def add(a: int, b: int) -> int:\n    return a + b\n"},
    )
    ok = eng.solve(safe_req)
    assert ok.success is True
    assert ok.output["functions"] == ["add"]

    bad_req = CognitiveRequest(
        "r2",
        "inspect code",
        {"code", "security"},
        payload={"code": "def boom(x):\n    return eval(x)\n"},
    )
    bad = eng.solve(bad_req)
    assert bad.success is False
    assert "eval" in bad.output["forbidden_calls"]

    allow_req = CognitiveRequest(
        "r3",
        "inspect allowlisted",
        {"code", "security"},
        payload={"code": "def run(c):\n    exec(c)  # saleha: allow-exec\n"},
    )
    allowed = eng.solve(allow_req)
    assert allowed.success is True
    assert allowed.output["allowlisted_calls"] == ["L2:exec"]


def test_formal_smt_engine_proves_max_clamp_and_skips_path_join() -> None:
    eng = FormalSMTEngine()
    if not Z3_AVAILABLE:
        return
    clamp_res = eng.solve(
        CognitiveRequest(
            "smt_clamp",
            "prove max clamp",
            {"math", "formal_proof"},
            payload={
                "code": "def solve(x):\n    denom = max(1e-7, x)\n    return 1.0 / denom\n",
                "function_name": "solve",
            },
        )
    )
    assert clamp_res.success is True
    assert clamp_res.output["divisions_proven_safe"] == 1

    path_res = eng.solve(
        CognitiveRequest(
            "smt_path",
            "skip path join",
            {"math", "formal_proof"},
            payload={
                "code": "def solve(root):\n    return root / 'subdir'\n",
                "function_name": "solve",
            },
        )
    )
    assert path_res.success is True
    assert path_res.output["divisions_found"] == 0


def test_formal_smt_engine_proves_guarded_division_or_honestly_skips() -> None:
    eng = FormalSMTEngine()
    req = CognitiveRequest(
        "smt1",
        "prove safe div",
        {"math", "formal_proof"},
        payload={
            "code": "def solve(a, b):\n    if b == 0:\n        return 0\n    return a / b\n",
            "function_name": "solve",
        },
    )
    res = eng.solve(req)
    if Z3_AVAILABLE:
        assert res.success is True
        assert res.output["divisions_proven_safe"] == 1
    else:
        assert res.success is False
        assert res.output["z3_available"] is False


def test_capability_genome_engine_executes_with_epigenetic_context() -> None:
    genome = CapabilityGenome(
        "g1",
        0,
        [
            CapabilityGene("fp", "filter_positive", "list", "list", epigenetic_tags=("clean",)),
            CapabilityGene("sq", "square", "list", "list"),
        ],
    )
    eng = CapabilityGenomeEngine(genome)
    res_clean = eng.solve(
        CognitiveRequest("c1", "run", {"pipeline"}, payload={"data": [-2.0, 3.0], "context_tags": ["clean"]})
    )
    assert res_clean.success is True
    assert res_clean.output == [9.0]

    res_raw = eng.solve(
        CognitiveRequest("c2", "run", {"pipeline"}, payload={"data": [-2.0, 3.0], "context_tags": []})
    )
    assert res_raw.output == [4.0, 9.0]


def test_integrated_aiep_pipeline_updates_problem_state_and_enforces_hape(tmp_path: Path) -> None:
    pipe = IntegratedAIEPPipeline(tmp_path / "integrated.sqlite")
    ps = ProblemState("ps_1", "Verify safe code")
    ps.register_hypothesis("h1", "AST engine validates safe code", "Rejects safe code", prior_prob=0.5)

    # Irreversible without human confirmation must be blocked by HAPE.
    with pytest.raises(PermissionError, match="HAPE blocked"):
        pipe.execute_guarded_cycle(
            problem_state=ps,
            hypothesis_id="h1",
            project_id="proj_sec",
            task_id="t_blocked",
            objective="Build code security check",
            output_check=lambda out: True,
            execution_check=lambda out: True,
            generalization_check=lambda out: True,
            payload={"code": "def f():\n    return 1\n"},
            irreversible=True,
            human_confirmed=False,
        )

    store = {"applied": True}
    rep = pipe.execute_guarded_cycle(
        problem_state=ps,
        hypothesis_id="h1",
        project_id="proj_sec",
        task_id="t_ok",
        objective="Build code security check",
        output_check=lambda out: out["safe"] is True,
        execution_check=lambda out: out["syntax_ok"] is True,
        generalization_check=lambda out: isinstance(out["functions"], list),
        payload={"code": "def f():\n    return 1\n"},
        irreversible=True,
        human_confirmed=True,
        write_fn=lambda: True,
        read_back_fn=lambda: store["applied"],
        postcondition_fn=lambda val: val is True,
    )
    assert rep.aiep_outcome.verdict.accepted is True
    assert rep.read_after_write is not None and rep.read_after_write.overall_success is True
    assert rep.problem_state_status == EpistemicStatus.VALIDATED.value
    assert rep.problem_state_confidence > 0.75
    pipe.close()
