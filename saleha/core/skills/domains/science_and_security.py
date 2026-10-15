"""Life sciences and cybersecurity skills.

Sequence arithmetic and secret detection are both exact problems. In a lab the
arithmetic decides whether a construct is valid; in a security review a missed
secret is a credential in a git history. Both deserve a function that can be
tested, rather than a confident paragraph.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Tuple

DNA_BASES = {"A", "C", "G", "T", "U"}
CODON_TABLE = {
    "TTT": "F", "TTC": "F", "TTA": "L", "TTG": "L",
    "CTT": "L", "CTC": "L", "CTA": "L", "CTG": "L",
    "ATT": "I", "ATC": "I", "ATA": "I", "ATG": "M",
    "GTT": "V", "GTC": "V", "GTA": "V", "GTG": "V",
    "TCT": "S", "TCC": "S", "TCA": "S", "TCG": "S",
    "CCT": "P", "CCC": "P", "CCA": "P", "CCG": "P",
    "ACT": "T", "ACC": "T", "ACA": "T", "ACG": "T",
    "GCT": "A", "GCC": "A", "GCA": "A", "GCG": "A",
    "TAT": "Y", "TAC": "Y", "TAA": "*", "TAG": "*",
    "CAT": "H", "CAC": "H", "CAA": "Q", "CAG": "Q",
    "AAT": "N", "AAC": "N", "AAA": "K", "AAG": "K",
    "GAT": "D", "GAC": "D", "GAA": "E", "GAG": "E",
    "TGT": "C", "TGC": "C", "TGA": "*", "TGG": "W",
    "CGT": "R", "CGC": "R", "CGA": "R", "CGG": "R",
    "AGT": "S", "AGC": "S", "AGA": "R", "AGG": "R",
    "GGT": "G", "GGC": "G", "GGA": "G", "GGG": "G",
}
COMPLEMENT = {"A": "T", "T": "A", "G": "C", "C": "G", "U": "A", "N": "N"}

# Providers whose key shapes are distinctive enough to match without false-
# positive storms. The value part is capped so a long identifier cannot cause a
# pathological backtrack on a big blob.
_SECRET_PATTERNS: List[Tuple[str, "re.Pattern[str]"]] = [
    ("aws_access_key_id", re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,255}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("stripe_key", re.compile(r"\b[rs]k_(?:live|test)_[0-9A-Za-z]{10,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b")),
    ("connection_string_password", re.compile(
        r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s:@/]+:([^\s@/]{3,})@", re.I)),
    ("basic_auth_url", re.compile(r"\bhttps?://[^\s:/@]+:[^\s@/]{3,}@[^\s/]+", re.I)),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9_\-\.=]{20,}")),
    ("ssh_private_key_ref", re.compile(r"(?i)\b(?:aws_secret_access_key|api[_-]?key|secret[_-]?key|"
                                       r"password|passwd|token)\s*[=:]\s*[\"']?([^\s\"',]{8,})")),
]

_PLACEHOLDER_VALUES = {
    "changeme", "password", "secret", "example", "placeholder", "your_key_here",
    "none", "null", "todo", "xxxxx", "test", "dummy", "redacted",
}


def _require_text(context: Dict[str, Any], key: str) -> str:
    value = context.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing required input: {key} (a non-empty string)")
    return value


def gc_content(context: Dict[str, Any]) -> Dict[str, Any]:
    """GC fraction and base composition of a DNA/RNA sequence.

    Ambiguous bases are counted and reported rather than dropped, because a
    sequence of N's has a real GC content of zero and saying "0.0%" without
    noting the N's would hide that the input was not a usable sequence.
    """
    sequence = _require_text(context, "sequence").upper().replace(" ", "")
    sequence = re.sub(r"[^ACGTUN]", "", sequence)
    if not sequence:
        raise ValueError("sequence contains no recognised bases (A, C, G, T, U, N)")

    counts = {base: sequence.count(base) for base in ("A", "C", "G", "T", "U", "N")}
    length = len(sequence)
    resolved = length - counts["N"]
    gc = counts["G"] + counts["C"]
    gc_fraction = gc / resolved if resolved else 0.0

    return {
        "status": "ok",
        "length": length,
        "resolved_bases": resolved,
        "ambiguous_bases": counts["N"],
        "counts": counts,
        "gc_count": gc,
        "gc_percent": round(gc_fraction * 100.0, 2),
        "gc_fraction": round(gc_fraction, 4),
        "coding_region": resolved > 0 and (resolved % 3 == 0),
        "note": ("Ambiguous bases were excluded from the fraction and are "
                 "counted separately." if counts["N"] else ""),
    }


def reverse_complement(context: Dict[str, Any]) -> Dict[str, Any]:
    """Reverse complement of a sequence, refusing bases it cannot complement."""
    sequence = _require_text(context, "sequence").upper().replace(" ", "")
    unsupported = sorted({base for base in sequence if base not in COMPLEMENT})
    if unsupported:
        raise ValueError(f"cannot complement base(s): {''.join(unsupported)}")
    return {
        "status": "ok",
        "input_length": len(sequence),
        "reverse_complement": "".join(COMPLEMENT[base] for base in reversed(sequence)),
    }


def translate_sequence(context: Dict[str, Any]) -> Dict[str, Any]:
    """Translate DNA to protein, reporting frame and where a stop codon lands.

    The trailing partial codon and the first in-frame stop are both reported;
    quietly translating a partial tail produces a protein length that does not
    match the construct.
    """
    sequence = _require_text(context, "sequence").upper().replace(" ", "")
    frame = int(context.get("frame", 0) or 0)
    if frame not in (0, 1, 2):
        raise ValueError("frame must be 0, 1 or 2")

    unsupported = sorted({base for base in sequence if base not in DNA_BASES})
    if unsupported:
        raise ValueError(f"sequence contains base(s) that are not DNA: {''.join(unsupported)}")

    coding = sequence[frame:]
    # U pairs with A in RNA, so an RNA input is read as its DNA equivalent for
    # the codon lookup rather than being rejected -- AUG is ATG.
    coding = coding.replace("U", "T")
    complete = coding[: (len(coding) // 3) * 3]
    trailing = coding[len(complete):]

    residues: List[str] = []
    stop_at = None
    for index in range(0, len(complete), 3):
        codon = complete[index:index + 3]
        residue = CODON_TABLE[codon]
        if residue == "*" and stop_at is None:
            stop_at = index // 3 + 1
            residues.append("*")
            break
        residues.append(residue)

    protein = "".join(residues)
    return {
        "status": "ok",
        "frame": frame,
        "codons_translated": len(residues),
        "stop_codon_at_codon": stop_at,
        "protein": protein,
        "protein_length": len(protein),
        "has_stop_codon": "*" in protein,
        "incomplete_trailing_bases": len(trailing),
        "note": (f"{len(trailing)} trailing base(s) do not form a codon and were "
                 "not translated." if trailing else ""),
    }


def gc_enrichment_window(context: Dict[str, Any]) -> Dict[str, Any]:
    """Sliding GC window, for locating a GC-rich region in a sequence."""
    sequence = _require_text(context, "sequence").upper().replace(" ", "")
    sequence = re.sub(r"[^ACGT]", "", sequence)
    window = int(context.get("window", 20) or 20)
    if window <= 0:
        raise ValueError("window must be positive")
    if len(sequence) < window:
        raise ValueError(
            f"sequence of {len(sequence)} bases is shorter than the window of {window}")
    step = int(context.get("step", 1) or 1)
    if step <= 0:
        raise ValueError("step must be positive")

    windows: List[Dict[str, Any]] = []
    for start in range(0, len(sequence) - window + 1, step):
        chunk = sequence[start:start + window]
        gc = chunk.count("G") + chunk.count("C")
        windows.append({
            "start": start, "end": start + window,
            "gc_count": gc, "gc_percent": round(gc / window * 100.0, 2),
        })
    richest = max(windows, key=lambda w: w["gc_count"])
    return {
        "status": "ok",
        "sequence_length": len(sequence),
        "window": window,
        "window_count": len(windows),
        "overall_gc_percent": round(
            (sequence.count("G") + sequence.count("C")) / len(sequence) * 100.0, 2),
        "richest_window": richest,
        "windows": windows,
    }


def secret_scanner(context: Dict[str, Any]) -> Dict[str, Any]:
    """Find credential-shaped strings and redact them.

    Placeholder values (`changeme`, `your_key_here`, `xxxxx`) are counted
    separately from real-looking secrets, so a file full of example values is
    not reported as a wall of leaked credentials -- which is how scanners get
    switched off.
    """
    text = _require_text(context, "text")
    findings: List[Dict[str, Any]] = []
    redacted = text

    for kind, pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(text):
            value = match.group(0)
            candidate = match.groups()[0] if match.groups() else value
            if candidate.strip().lower() in _PLACEHOLDER_VALUES:
                findings.append({
                    "kind": kind, "start": match.start(), "end": match.end(),
                    "placeholder": True, "preview": "[placeholder]",
                })
                continue
            preview = value[:6] + "..." if len(value) > 10 else "[redacted]"
            findings.append({
                "kind": kind, "start": match.start(), "end": match.end(),
                "placeholder": False, "preview": preview,
            })
            redacted = redacted.replace(value, f"[{kind.upper()}_REDACTED]", 1)

    real = [f for f in findings if not f["placeholder"]]
    return {
        "status": "ok",
        "total_matches": len(findings),
        "likely_real_secrets": len(real),
        "placeholders": len(findings) - len(real),
        "kinds_found": sorted({f["kind"] for f in real}),
        "findings": findings,
        "redacted_text": redacted,
        "clean": not real,
    }


def entropy_of(text: str) -> float:
    """Shannon entropy in bits per character."""
    if not text:
        return 0.0
    counts: Dict[str, int] = {}
    for char in text:
        counts[char] = counts.get(char, 0) + 1
    length = len(text)
    return -sum((n / length) * math.log2(n / length) for n in counts.values())


HANDLERS = {
    "gc-content-codon-composition": gc_content,
    "dna-reverse-complement-generator": reverse_complement,
    "codon-translation-protein-synthesizer": translate_sequence,
    "gc-enrichment-window-finder": gc_enrichment_window,
    "hardcoded-secret-scanner": secret_scanner,
}

TESTS = {
    "gc-content-codon-composition": '''
def test_a_balanced_sequence():
    out = gc_content({"sequence": "GCGC"})
    assert out["gc_percent"] == 100.0
    assert out["length"] == 4


def test_mixed_composition():
    out = gc_content({"sequence": "ATAT"})
    assert out["gc_percent"] == 0.0
    assert out["counts"]["A"] == 2


def test_ambiguous_bases_are_counted_not_hidden():
    out = gc_content({"sequence": "GCGCNNNN"})
    assert out["length"] == 8
    assert out["ambiguous_bases"] == 4
    assert out["gc_percent"] == 100.0    # resolved bases only
    assert "excluded from the fraction" in out["note"]


def test_lowercase_and_whitespace_are_accepted():
    assert gc_content({"sequence": "gc gc"})["gc_percent"] == 100.0


def test_a_sequence_with_no_bases_is_refused():
    for sequence in ("", "   ", "xxxx"):
        try:
            gc_content({"sequence": sequence})
        except ValueError:
            continue
        raise AssertionError(f"sequence {sequence!r} has no bases and must be refused")
''',
    "dna-reverse-complement-generator": '''
def test_complement_and_reverse():
    out = reverse_complement({"sequence": "ATGC"})
    assert out["reverse_complement"] == "GCAT"


def test_rna_u_pairs_with_a():
    # reversed("AUGC") = "CGUA", complemented = G C A T
    assert reverse_complement({"sequence": "AUGC"})["reverse_complement"] == "GCAT"


def test_complementing_twice_returns_the_original():
    once = reverse_complement({"sequence": "ACGTTGCA"})["reverse_complement"]
    twice = reverse_complement({"sequence": once})["reverse_complement"]
    assert twice == "ACGTTGCA"


def test_an_unsupported_base_is_refused_with_the_base_named():
    try:
        reverse_complement({"sequence": "ATXG"})
    except ValueError as exc:
        assert "X" in str(exc)
        return
    raise AssertionError("an unknown base must be refused, not silently dropped")
''',
    "codon-translation-protein-synthesizer": '''
def test_a_start_codon_translates_to_methionine():
    out = translate_sequence({"sequence": "ATGGCC"})
    assert out["protein"] == "MA"
    assert out["protein_length"] == 2


def test_a_stop_codon_terminates_and_is_reported():
    out = translate_sequence({"sequence": "ATGTAA"})
    assert out["has_stop_codon"] is True
    assert out["stop_codon_at_codon"] == 2


def test_a_trailing_partial_codon_is_reported_not_translated():
    out = translate_sequence({"sequence": "ATGGCCA"})
    assert out["incomplete_trailing_bases"] == 1
    assert out["protein_length"] == 2
    assert "do not form a codon" in out["note"]


def test_a_reading_frame_shifts_the_result():
    assert translate_sequence({"sequence": "AATGGCC", "frame": 1})["protein"] == "MA"


def test_an_invalid_frame_is_refused():
    for frame in (3, -1):
        try:
            translate_sequence({"sequence": "ATG", "frame": frame})
        except ValueError:
            continue
        raise AssertionError(f"frame {frame} must be refused")


def test_rna_input_is_accepted():
    assert translate_sequence({"sequence": "AUGGCC"})["protein"] == "MA"


def test_non_dna_is_refused():
    try:
        translate_sequence({"sequence": "ATGXYZ"})
    except ValueError:
        return
    raise AssertionError("non-DNA input must be refused, not translated as codons")
''',
    "gc-enrichment-window-finder": '''
def test_the_richest_window_is_found():
    out = gc_enrichment_window({
        "sequence": "ATATATATAT" + "GGGGGGGGGG" + "ATATATATAT",
        "window": 10,
    })
    assert out["richest_window"]["start"] == 10
    assert out["richest_window"]["gc_percent"] == 100.0


def test_windows_tile_the_sequence():
    out = gc_enrichment_window({"sequence": "ATGCATGCATGC", "window": 4, "step": 4})
    assert out["window_count"] == 3


def test_a_window_longer_than_the_sequence_is_refused():
    try:
        gc_enrichment_window({"sequence": "ATGC", "window": 100})
    except ValueError:
        return
    raise AssertionError("a window longer than the sequence must be refused, not averaged")


def test_a_non_positive_window_is_refused():
    for window in (0, -5):
        try:
            gc_enrichment_window({"sequence": "ATGCATGC", "window": window})
        except ValueError:
            continue
        raise AssertionError(f"window {window} must be refused")
''',
    "hardcoded-secret-scanner": '''
def test_an_aws_key_is_found_and_redacted():
    text = "AWS_ACCESS_KEY_ID = AKIAIOSFODNN7EXAMPLE"
    out = secret_scanner({"text": text})
    assert out["likely_real_secrets"] >= 1
    assert "aws_access_key_id" in out["kinds_found"]
    assert "AKIAIOSFODNN7EXAMPLE" not in out["redacted_text"]


def test_a_private_key_block_is_found():
    out = secret_scanner({"text": "-----BEGIN RSA PRIVATE KEY-----\\nabc\\n"})
    assert "private_key_block" in out["kinds_found"]


def test_a_password_in_a_connection_string_is_found():
    out = secret_scanner({"text": "postgres://admin:hunter2pass@db:5432/app"})
    assert "connection_string_password" in out["kinds_found"]
    assert "hunter2pass" not in out["redacted_text"]


def test_placeholders_are_counted_separately():
    out = secret_scanner({"text": "password = changeme"})
    assert out["likely_real_secrets"] == 0
    assert out["placeholders"] >= 1
    assert out["clean"] is True


def test_clean_text_is_clean():
    out = secret_scanner({"text": "def add(a, b): return a + b"})
    assert out["clean"] is True
    assert out["total_matches"] == 0


def test_empty_input_is_refused():
    for params in ({}, {"text": ""}, {"text": "   "}):
        try:
            secret_scanner(params)
        except ValueError:
            continue
        raise AssertionError(f"empty input must be refused, got a result for {params}")
''',
}
