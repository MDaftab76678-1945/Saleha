"""Domain skills for the verticals Saleha is meant to work in.

Every module here exports two things:

  * `HANDLERS` -- `skill name -> callable(context) -> result dict`;
  * `TESTS`    -- `skill name -> pytest source`.

A handler is attached to a skill only after those tests pass, run by
`deterministic_handlers._self_test`. Nothing here registers itself, and nothing
here decides its own risk level: the only thing a module can do is offer a
function and the tests that would catch it being wrong.
"""

from __future__ import annotations

import importlib
from typing import Dict, List

MODULES: List[str] = [
    "engineering",
    "healthcare",
    "financial_services",
    "business",
    "education",
    "science_and_security",
]

# Skill name -> (domain, description, trigger keywords).
#
# Names already in the 1,000-skill catalog are declared here too and skipped at
# registration, so this table is a complete map of the domain work rather than a
# patch list that has to be kept in step with the catalog by hand.
#
# `handler=True` means the skill computes its answer in Python and is verified by
# the tests in the module. `handler=False` means the work is judgement -- drafting
# a notice, reading a contract, triaging a ticket -- so the skill is a specialist
# work order for a model and is never reported as verified.
DOMAIN_SKILLS: Dict[str, tuple] = {
    # --- coding / code modernization (code_refactoring, ai_ml_llm) ---
    "unused-import-pruner-ast": ("code_refactoring",
        "Finds imported names a module never references, with the reason each is unused.",
        ["unused", "imports", "dead", "import", "cleanup", "ast", "prune"]),
    "dead-code-elimination-ast": ("code_refactoring",
        "Finds statements made unreachable by a return, raise, break or continue.",
        ["dead", "code", "unreachable", "elimination", "ast", "cleanup"]),
    "broad-except-swallow-auditor": ("code_refactoring",
        "Counts bare excepts and except-Exception passes that discard the reason for failure.",
        ["bare", "except", "swallow", "silent", "catch", "error", "handling"]),
    "cyclomatic-complexity-reducer": ("code_refactoring",
        "Computes McCabe complexity per function from the AST, with every decision traced to a line.",
        ["complexity", "cyclomatic", "mccabe", "refactor", "reduce", "ast"]),
    "function-calling-parser": ("ai_ml_llm",
        "Validates a tool call's name and arguments against its schema, naming every offending field.",
        ["tool", "calling", "function", "schema", "validation", "agent", "arguments"]),

    # --- healthcare ---
    "hipaa-safe-harbor-deidentify": ("healthcare",
        "Removes the 18 Safe Harbor identifier types from clinical text and reports what it checked.",
        ["hipaa", "phi", "deidentify", "de-identification", "safe", "harbor",
         "privacy", "patient", "clinical", "redact"]),
    "clinical-dosage-weight-calculator": ("healthcare",
        "Computes a weight-based dose and refuses it when it exceeds a stated ceiling.",
        ["dosage", "dose", "weight", "clinical", "mg", "kg", "prescription", "max"]),

    # --- financial services ---
    "double-entry-accounting-ledger": ("financial_services",
        "Proves a journal balances, naming the entries that do not.",
        ["ledger", "double", "entry", "journal", "balance", "debit", "credit", "accounting"]),
    "pci-dss-card-data-tokenization": ("financial_services",
        "Validates a card number's Luhn checksum and masks it, without claiming the card exists.",
        ["pci", "luhn", "card", "tokenization", "payment", "checksum", "mask"]),
    "compound-interest-calculator": ("financial_services",
        "Future value with optional recurring contributions, stepped monthly to the cent.",
        ["compound", "interest", "calculator", "growth", "savings", "finance"]),
    "loan-amortisation-schedule": ("financial_services",
        "Builds a payment schedule required to reconcile to a zero balance.",
        ["loan", "amortisation", "amortization", "schedule", "mortgage", "payment", "repay"]),

    # --- commerce / sales / small business / nonprofits / legal ---
    "order-total-discount-tax-calculator": ("commerce",
        "Totals an order with discount and tax, rounding once at the end.",
        ["order", "total", "discount", "tax", "cart", "checkout", "invoice", "subtotal"]),
    "sales-pipeline-weighted-forecast": ("sales",
        "Weights a pipeline by probability and reports the optimism in the number.",
        ["sales", "pipeline", "forecast", "weighted", "quota", "probability", "deal"]),
    "small-business-cash-runway-calculator": ("small_business",
        "Months of runway from cash on hand, flagging months too variable to average.",
        ["cash", "runway", "small", "business", "burn", "solvency", "months"]),
    "sme-break-even-unit-calculator": ("small_business",
        "Break-even units and revenue, refusing the cases where there is none.",
        ["break", "even", "sme", "small", "business", "units", "margin", "contribution"]),
    "nonprofit-donor-restriction-ledger": ("nonprofit",
        "Checks restricted donations are not spent outside their restriction.",
        ["nonprofit", "donor", "restricted", "restriction", "charity", "funds", "grant"]),
    "invoice-aging-bucket-report": ("commerce",
        "Buckets receivables by age from an explicit as-of date.",
        ["invoice", "aging", "receivable", "buckets", "overdue", "ar", "collections"]),
    "statutory-deadline-date-calculator": ("legal",
        "Adds a statutory period to a trigger date, reporting both counting rules.",
        ["legal", "statute", "deadline", "limitation", "due", "date", "court", "filing"]),

    # --- education ---
    "gpa-credit-weighted-calculator": ("higher_education",
        "Credit-weighted GPA with a course breakdown and pass/fail exclusions stated.",
        ["gpa", "grade", "point", "average", "credit", "transcript", "university", "student"]),
    "k12-rubric-weighted-scorer": ("k12_teachers",
        "Scores a weighted rubric, refusing a criterion set that cannot total 100.",
        ["rubric", "k12", "teacher", "score", "grading", "criteria", "weight", "classroom"]),
    "k12-grade-curve-applier": ("k12_teachers",
        "Applies a curve and reports scores past the ceiling instead of clamping them.",
        ["curve", "grade", "k12", "teacher", "grading", "adjust", "ceiling"]),
    "k12-missing-work-policy-applier": ("k12_teachers",
        "Applies an explicit missing-work policy, zero or excuse.",
        ["missing", "work", "homework", "k12", "teacher", "policy", "grade"]),

    # --- life sciences ---
    "gc-content-codon-composition": ("life_sciences",
        "GC fraction and base composition, counting ambiguous bases instead of hiding them.",
        ["gc", "content", "sequence", "dna", "rna", "composition", "bioinformatics"]),
    "dna-reverse-complement-generator": ("life_sciences",
        "Reverse complement of a sequence, refusing bases it cannot complement.",
        ["dna", "rna", "reverse", "complement", "sequence", "primer", "strand"]),
    "codon-translation-protein-synthesizer": ("life_sciences",
        "Translates DNA to protein, reporting the frame and where a stop codon lands.",
        ["codon", "translate", "protein", "sequence", "orf", "amino", "acid", "translation"]),
    "gc-enrichment-window-finder": ("life_sciences",
        "Sliding GC window for locating a GC-rich region in a sequence.",
        ["gc", "enrichment", "window", "sequence", "genomic", "region", "sliding"]),

    # --- cybersecurity ---
    # Served by the pre-existing `security_devsecops` domain, which already
    # carries `hardcoded-secret-scanner` and its tested handler. Declared here
    # so the domain map names every vertical.
    "hardcoded-secret-scanner": ("security_devsecops",
        "Finds credential-shaped strings, counting placeholders apart from real-looking secrets.",
        ["secret", "scanner", "credential", "hardcoded", "password", "token", "leak", "api", "key"]),
}


def collect(handlers: Dict[str, object], tests: Dict[str, str]) -> None:
    """Merge every domain module's HANDLERS and TESTS into the two registries."""
    for name in MODULES:
        module = importlib.import_module(f"{__name__}.{name}")
        handlers.update(getattr(module, "HANDLERS", {}))
        tests.update(getattr(module, "TESTS", {}))


def handler_names() -> List[str]:
    """Every domain skill name that has a handler, without running any tests."""
    handlers: Dict[str, object] = {}
    tests: Dict[str, str] = {}
    collect(handlers, tests)
    return sorted(handlers)


def handler_without_tests() -> List[str]:
    """Handlers with no test block -- these can never be attached."""
    handlers: Dict[str, object] = {}
    tests: Dict[str, str] = {}
    collect(handlers, tests)
    return sorted(set(handlers) - set(tests))


def skills_missing_from(catalog: object) -> List[str]:
    """Declared domain skills the catalog does not carry yet."""
    return sorted(name for name in DOMAIN_SKILLS if name not in catalog.list_skill_names())


def unverified_domain_skills() -> List[str]:
    """Domain skills with no handler: these run as a work order, never verified."""
    handlers: Dict[str, object] = {}
    tests: Dict[str, str] = {}
    collect(handlers, tests)
    return sorted(name for name in DOMAIN_SKILLS if name not in handlers)
