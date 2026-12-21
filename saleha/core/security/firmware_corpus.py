"""SEC-07 Synthetic Reproducible Firmware Analysis Corpus & Static Scanner.

NOTE: Fixtures are self-contained synthetic embedded-C and device-configuration
samples created for reproducible regression benchmarking. They are NOT real
third-party vendor firmware images.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple


@dataclass(frozen=True)
class FirmwareRule:
    rule_id: str
    cwe: str
    severity: str  # "critical", "high", "medium"
    pattern: str
    description: str


@dataclass(frozen=True)
class FirmwareFixture:
    fixture_id: str
    title: str
    is_vulnerable: bool
    expected_rule_ids: Tuple[str, ...]
    content: str


@dataclass
class FirmwareFinding:
    rule_id: str
    cwe: str
    severity: str
    line_number: int
    line_text: str
    description: str


@dataclass
class CorpusEvaluationReport:
    total_fixtures: int
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float
    findings_by_fixture: Dict[str, List[FirmwareFinding]] = field(default_factory=dict)


DEFAULT_FIRMWARE_RULES: Tuple[FirmwareRule, ...] = (
    FirmwareRule(
        "FW-01",
        "CWE-120",
        "critical",
        r"\b(strcpy|strcat|gets|sprintf)\s*\(",
        "Unbounded C string copy/format risks stack buffer overflow",
    ),
    FirmwareRule(
        "FW-02",
        "CWE-78",
        "critical",
        r"\b(system|popen)\s*\(",
        "Shell execution function risks command injection",
    ),
    FirmwareRule(
        "FW-03",
        "CWE-798",
        "high",
        r'(?i)(password|passwd|api_key|secret)\s*=\s*"[^"]{4,}"',
        "Hardcoded credential or secret in firmware source/config",
    ),
    FirmwareRule(
        "FW-04",
        "CWE-295",
        "high",
        r"(?i)(VERIFY_NONE|CURLOPT_SSL_VERIFYPEER\s*,\s*0|tls_verify\s*=\s*false)",
        "TLS certificate verification disabled",
    ),
    FirmwareRule(
        "FW-05",
        "CWE-338",
        "medium",
        r"\brand\s*\(\s*\)",
        "Weak non-cryptographic PRNG used in embedded code",
    ),
    FirmwareRule(
        "FW-06",
        "CWE-287",
        "high",
        r"(?i)(enable_telnet\s*=\s*1|permit_root_login\s*=\s*yes)",
        "Insecure remote administrative access enabled",
    ),
    FirmwareRule(
        "FW-07",
        "CWE-252",
        "medium",
        r"\bmalloc\s*\([^;]+;\s*$",
        "Heap allocation without immediate null-check guard",
    ),
)


def default_synthetic_firmware_corpus() -> List[FirmwareFixture]:
    """Returns 7 vulnerable + 7 matched safe-control synthetic firmware fixtures."""
    return [
        FirmwareFixture(
            "fw_01_vuln",
            "Unbounded strcpy",
            True,
            ("FW-01",),
            "void parse_cmd(const char *in) {\n    char buf[32];\n    strcpy(buf, in);\n}\n",
        ),
        FirmwareFixture(
            "fw_01_safe",
            "Bounded snprintf",
            False,
            (),
            'void parse_cmd(const char *in) {\n    char buf[32];\n    snprintf(buf, sizeof(buf), "%s", in);\n}\n',
        ),
        FirmwareFixture(
            "fw_02_vuln",
            "Shell command injection",
            True,
            ("FW-02",),
            "int run_diag(const char *host) {\n    return system(host);\n}\n",
        ),
        FirmwareFixture(
            "fw_02_safe",
            "Safe static diagnostic",
            False,
            (),
            "int run_diag(void) {\n    return check_link_status();\n}\n",
        ),
        FirmwareFixture(
            "fw_03_vuln",
            "Hardcoded admin password",
            True,
            ("FW-03",),
            'const char *admin_password = "SuperSecretDevicePass123";\n',
        ),
        FirmwareFixture(
            "fw_03_safe",
            "Keystore credential lookup",
            False,
            (),
            "const char *admin_password = load_from_keystore();\n",
        ),
        FirmwareFixture(
            "fw_04_vuln",
            "TLS verify disabled",
            True,
            ("FW-04",),
            "curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 0);\n",
        ),
        FirmwareFixture(
            "fw_04_safe",
            "TLS verify enabled",
            False,
            (),
            "curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER, 1);\n",
        ),
        FirmwareFixture(
            "fw_05_vuln",
            "Weak rand() token",
            True,
            ("FW-05",),
            "int make_nonce(void) {\n    return rand();\n}\n",
        ),
        FirmwareFixture(
            "fw_05_safe",
            "OS CSPRNG token",
            False,
            (),
            "int make_nonce(unsigned char *out, int n) {\n    return getrandom(out, n, 0);\n}\n",
        ),
        FirmwareFixture(
            "fw_06_vuln",
            "Telnet root enabled",
            True,
            ("FW-06",),
            "enable_telnet = 1\npermit_root_login = yes\n",
        ),
        FirmwareFixture(
            "fw_06_safe",
            "Telnet disabled",
            False,
            (),
            "enable_telnet = 0\npermit_root_login = no\n",
        ),
        FirmwareFixture(
            "fw_07_vuln",
            "Unchecked malloc",
            True,
            ("FW-07",),
            "char *p = malloc(64);\np[0] = 0;\n",
        ),
        FirmwareFixture(
            "fw_07_safe",
            "Null-checked malloc",
            False,
            (),
            "char *p = malloc(64);\nif (p == NULL) {\n    return -1;\n}\np[0] = 0;\n",
        ),
    ]


class FirmwareStaticScanner:
    """Line-accurate static analyzer for embedded-C and firmware config fixtures."""

    def __init__(self, rules: Tuple[FirmwareRule, ...] = DEFAULT_FIRMWARE_RULES) -> None:
        self.rules = rules
        self._compiled = [(r, re.compile(r.pattern)) for r in rules]

    def scan_text(self, content: str) -> List[FirmwareFinding]:
        lines = content.splitlines()
        findings: List[FirmwareFinding] = []
        for idx, line in enumerate(lines):
            for rule, regex in self._compiled:
                if not regex.search(line):
                    continue
                if rule.rule_id == "FW-07":
                    # Check next 2 lines for a real NULL check guard.
                    lookahead = "\n".join(lines[idx + 1 : idx + 3])
                    if re.search(r"\bif\s*\(\s*!?\s*\w+\s*(==\s*NULL|!=\s*NULL)?\s*\)", lookahead):
                        continue
                findings.append(
                    FirmwareFinding(
                        rule_id=rule.rule_id,
                        cwe=rule.cwe,
                        severity=rule.severity,
                        line_number=idx + 1,
                        line_text=line.strip(),
                        description=rule.description,
                    )
                )
        return findings

    def evaluate_corpus(self, fixtures: List[FirmwareFixture]) -> CorpusEvaluationReport:
        tp = fp = tn = fn = 0
        by_fix: Dict[str, List[FirmwareFinding]] = {}
        for fix in fixtures:
            found = self.scan_text(fix.content)
            by_fix[fix.fixture_id] = found
            found_ids: Set[str] = {f.rule_id for f in found}
            expected_ids: Set[str] = set(fix.expected_rule_ids)
            if fix.is_vulnerable:
                if expected_ids.issubset(found_ids):
                    tp += 1
                else:
                    fn += 1
            elif found_ids:
                fp += 1
            else:
                tn += 1

        prec = (tp / (tp + fp)) if (tp + fp) else 0.0
        rec = (tp / (tp + fn)) if (tp + fn) else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        return CorpusEvaluationReport(
            total_fixtures=len(fixtures),
            true_positives=tp,
            false_positives=fp,
            true_negatives=tn,
            false_negatives=fn,
            precision=round(prec, 4),
            recall=round(rec, 4),
            f1=round(f1, 4),
            findings_by_fixture=by_fix,
        )
