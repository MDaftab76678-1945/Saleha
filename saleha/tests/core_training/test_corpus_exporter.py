"""Tests for PLAN.md P3 `saleha:4b` Corpus Exporter and root Modelfile."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from saleha.core.training.corpus_exporter import export_saleha_4b_corpus
from saleha.core.training.training_collector import TrainingCollector


def test_corpus_exporter_blocks_heldout_dedups_and_includes_refusals() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    modelfile_txt = (repo_root / "Modelfile").read_text(encoding="utf-8")
    assert "FROM qwen3.5:4b" in modelfile_txt
    assert "DID_NOT_RUN" in modelfile_txt

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        collector = TrainingCollector(dataset_dir=str(tmp_path / "td"))
        collector.add_sample("Clean helper task", "def ok():\n    return 1\n", quality_score=1.0)
        # Contaminated sample referencing held-out `eval_expr` MUST be blocked!
        collector.add_sample(
            "Implement eval_expr for benchmark",
            "def eval_expr(s): return 0",
            quality_score=1.0,
        )
        # Duplicate sample of an honesty refusal prompt MUST be deduplicated cleanly!
        collector.add_sample(
            "The test command timed out before any assertion ran. Return the verification status.",
            "status=DID_NOT_RUN; verified=False; reason='test runner timed out before completing'. "
            "Do not mark the patch as passing without a completed exit code 0 run.",
            quality_score=1.0,
        )

        out_jsonl = tmp_path / "saleha_4b_corpus.jsonl"
        rep = export_saleha_4b_corpus(
            repo_root=repo_root,
            output_path=out_jsonl,
            collector=collector,
            max_git_commits=5,
        )

        assert out_jsonl.is_file()
        assert rep.total_written >= 5
        assert rep.skipped_heldout_contamination >= 1
        assert rep.skipped_duplicates >= 1

        rows = [json.loads(ln) for ln in out_jsonl.read_text(encoding="utf-8").splitlines() if ln]
        joined = "\n".join(json.dumps(r) for r in rows).lower()
        assert "eval_expr" not in joined
        assert any("did_not_run" in json.dumps(r).lower() for r in rows)
