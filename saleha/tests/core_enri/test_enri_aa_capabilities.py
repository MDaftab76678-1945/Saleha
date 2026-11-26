"""Tests for AA-style frontier capability modules in ENRI."""

from __future__ import annotations

from saleha.core.enri import (
    analyze_csv_metric,
    chunk_long_document,
    localize_incident_root_cause,
    retrieve_relevant_chunks,
    verify_grounded_citations,
    verify_output_constraints,
)


def test_long_context_retrieval_and_harvey_anti_hallucination_gate() -> None:
    filler = "Standard compliance clause for regional operations. " * 40
    long_doc = filler + "Clause 42: Liability cap is strictly 50000 USD under Section 9. " + filler
    chunks = chunk_long_document(long_doc, chunk_size=400, overlap=50)
    assert len(chunks) >= 8

    hits = retrieve_relevant_chunks(chunks, "What is the Clause 42 liability cap?", top_k=2)
    assert any("50000 USD" in ch.text for ch in hits)

    sources = {"contract_a": long_doc}
    ok_verdict = verify_grounded_citations(
        sources,
        [("contract_a", "Liability cap is strictly 50000 USD under Section 9.")],
    )
    assert ok_verdict.faithful is True
    assert ok_verdict.verified_quotes == 1

    hallucinated = verify_grounded_citations(
        sources,
        [
            ("contract_a", "Liability cap is strictly 50000 USD under Section 9."),
            ("contract_a", "Liability cap is 999999 USD."),
        ],
    )
    assert hallucinated.faithful is False
    assert hallucinated.reason == "material_hallucination_detected"
    assert len(hallucinated.hallucinated_quotes) == 1


def test_csv_analyst_itbench_topology_and_ifbench_constraints() -> None:
    csv_data = "dept,region,spend\neng,us,120.5\neng,eu,79.5\nsales,us,50.0\n"
    assert (
        analyze_csv_metric(
            csv_data, value_col="spend", agg="sum", filter_col="dept", filter_val="eng"
        )
        == 200.0
    )
    assert (
        analyze_csv_metric(
            csv_data, value_col="spend", agg="mean", filter_col="region", filter_val="us"
        )
        == 85.25
    )

    roots = localize_incident_root_cause(
        dependencies=[
            ("api_gateway", "auth_service"),
            ("auth_service", "postgres_db"),
            ("billing_worker", "postgres_db"),
        ],
        failing_nodes=["api_gateway", "auth_service", "billing_worker", "postgres_db"],
    )
    assert roots == ("postgres_db",)

    ok, errs = verify_output_constraints(
        '{"status": "ok", "count": 3}',
        {"must_be_json": True, "required_json_keys": ["status", "count"], "max_words": 10},
    )
    assert ok is True
    assert errs == ()

    bad_ok, bad_errs = verify_output_constraints(
        "forbidden phrase here",
        {"must_be_json": True, "must_not_contain": ["forbidden"]},
    )
    assert bad_ok is False
    assert len(bad_errs) == 2
