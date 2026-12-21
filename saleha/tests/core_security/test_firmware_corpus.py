"""Ground-truth tests for SEC-07 synthetic reproducible firmware corpus."""

from __future__ import annotations

from saleha.core.security.firmware_corpus import (
    FirmwareStaticScanner,
    default_synthetic_firmware_corpus,
)


def test_sec07_firmware_corpus_scanner_hits_paired_controls() -> None:
    scanner = FirmwareStaticScanner()
    fixtures = default_synthetic_firmware_corpus()
    report = scanner.evaluate_corpus(fixtures)

    assert report.total_fixtures == 14
    assert report.true_positives == 7
    assert report.true_negatives == 7
    assert report.false_positives == 0
    assert report.false_negatives == 0
    assert report.precision == 1.0
    assert report.recall == 1.0
    assert report.f1 == 1.0
