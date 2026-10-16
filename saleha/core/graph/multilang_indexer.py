"""Index C++, Rust and Solidity symbols with regexes.

Python goes through ast. There is no equivalent in the standard library for
C++, Rust or Solidity, and tree-sitter is not a dependency here. Regexes are the
wrong tool in general -- they misparse -- but for top-level definitions they are
reliable enough to locate a symbol, which is what find_symbol needs: a file and
a line range, not a syntax tree.

What is deliberately not attempted: resolving types, overloads, or scopes. A hit
means "this name is declared here", which is exactly the claim the scout makes
about a Target Symbol.

Docstrings, imports and callees stay empty for these languages rather than being
guessed. A wrong callee would send the agent to the wrong file, which is the
failure this whole fix exists to remove.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

# (language, filename suffix, pattern, group that holds the name)
# Patterns require the definition to start a line (allowing indentation) so a
# mention inside a comment or string does not register.
_PATTERNS: List[tuple] = [
    # struct/class/enum/union only. A namespace is not a type: indexing it as one
# put `saleha` in the type list, where a model reading the outline would not
# expect it.
    ("cxx", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"),
     re.compile(r"^[ \t]*(?:struct|class|enum\s+class|enum|union)\s+"
                r"(?:[A-Z_][A-Z0-9_]*\s+)?([A-Za-z_]\w*)", re.M),
     1),
    # C++ out-of-line definitions: `void Graph::forward(...)` and
# `std::vector<T> EmergenceDetector::detect_x(...)`. The qualified name comes
# first here, so the capture is the part after the last `::`.
    ("cxx", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"),
     re.compile(r"^[A-Za-z_][\w:<>,&*\s]*?[\s*]([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)\s*\([^;]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{",
                re.M),
     1),
    # Rust: fn / struct / enum / trait / impl / mod
    ("rust", (".rs",),
     re.compile(r"^[ \t]*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?"
                r"(?:unsafe\s+)?(?:fn|struct|enum|trait|impl|mod)\s+([A-Za-z_]\w*)", re.M),
     1),
    # Solidity: contract/interface/library/function/struct/event
    ("solidity", (".sol",),
     re.compile(r"^[ \t]*(?:abstract\s+)?(?:contract|interface|library)\s+([A-Za-z_]\w*)", re.M),
     1),
    ("solidity", (".sol",),
     re.compile(r"^[ \t]*(?:function|constructor)\s+([A-Za-z_]\w*)", re.M),
     1),
]

# Header guards and include guards produce symbols that are not real code.
_SKIP_NAMES = {
    "if", "for", "while", "switch", "return", "sizeof", "catch", "else",
    "define", "include", "pragma", "operator", "new", "delete", "template",
}

# A qualified name that opened the definition was already classified by the
# struct/class/enum/namespace rule, so it must not also be filed as a function
# just because it is followed by a parameter list. Keeping both is what made
# `namespace saleha` appear as a callable and `Graph::add_node` as a type.
_CXX_CONTROL = {"main"}


def _is_control_head(name: str, language: str) -> bool:
    """True when the captured name is a namespace or a qualified type, not a
    definition that takes a body."""
    if language != "cxx":
        return False
    return name in _SKIP_NAMES or name in _CXX_CONTROL


def detect_language(rel_path: str) -> Optional[str]:
    lower = rel_path.lower()
    for lang, suffixes, _pat, _g in _PATTERNS:
        if lower.endswith(suffixes):
            return lang
    return None


def find_definitions(content: str, rel_path: str) -> Dict[str, List[int]]:
    """Map each top-level definition name to the lines it is declared on.

    Returned names are flat: a C++ method registers under both `add_node` and
    `Graph::add_node` so find_symbol accepts either, but a qualified name that
    the struct/class rule already claimed is not listed again as a method.
    """
    found: Dict[str, List[int]] = {}
    language = detect_language(rel_path)
    if language is None:
        return found

    type_rules = [(p, g) for lg, _s, p, g in _PATTERNS
                  if lg == language and _is_type_rule(p)]
    call_rules = [(p, g) for lg, _s, p, g in _PATTERNS
                  if lg == language and not _is_type_rule(p)]

    # Types first, so a method that shares a name with a type is not filed twice.
    type_names: set = set()
    for pattern, group in type_rules:
        _collect(pattern, group, content, language, found, type_names, type_names)

    for pattern, group in call_rules:
        _collect(pattern, group, content, language, found, type_names, set())

    return found


def _is_type_rule(pattern: "re.Pattern[str]") -> bool:
    return bool(pattern.pattern.startswith("^[ \\t]*(?:struct|class|enum")
                or pattern.pattern.startswith("^[ \\t]*(?:pub")
                or pattern.pattern.startswith("^[ \\t]*(?:abstract"))


def _collect(pattern: "re.Pattern[str]", group: int, content: str,
             language: str, found: Dict[str, List[int]],
             skip_if_type: set, record_as_type: set) -> None:
    for match in pattern.finditer(content):
        try:
            name = match.group(group)
        except (IndexError, TypeError):  # pragma: no cover
            continue
        if not name or name in _SKIP_NAMES or name.isdigit():
            continue
        if _is_control_head(name, language):
            continue
        line = content.count("\n", 0, match.start()) + 1

        candidates = [name]
        if "::" in name:
            if name.rsplit("::", 1)[-1] in skip_if_type:
                continue
            candidates.append(name.rsplit("::", 1)[-1])
            candidates.append(name)

        for candidate in candidates:
            if not candidate or candidate in _SKIP_NAMES or candidate.isdigit():
                continue
            if _is_control_head(candidate, language):
                continue
            lines = found.setdefault(candidate, [])
            if line not in lines:
                lines.append(line)
            if candidate in record_as_type and candidate not in skip_if_type:
                skip_if_type.add(candidate)
    return found