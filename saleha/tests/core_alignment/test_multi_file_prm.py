"""Tests for MultiFilePRM alignment verification."""
from saleha.core.alignment.multi_file_prm import MultiFilePRM, MultiFilePRMScore


def test_multi_file_prm_empty_cluster() -> None:
    prm = MultiFilePRM()
    score = prm.evaluate_file_cluster({})
    assert score.composite_score == 0.0
    assert not score.import_coherence
    assert not score.signature_alignment
    assert not score.contract_satisfaction
    assert "Empty file cluster." in score.diagnostics
