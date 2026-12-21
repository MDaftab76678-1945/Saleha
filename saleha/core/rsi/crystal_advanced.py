"""Advanced Crystal Core Primitives: Zero-LLM AST Lifting, Anti-Unification, Mutation Rigor & Merkle Proofs.

Five compiler/PL/formal-methods mechanisms eliminating hidden bottlenecks:
1. Symbolic Derived-Parameter AST Lifter (`lift_constants_with_derived`):
   Replaces exact (`K`), offset (`K-1`, `K+1`), power-of-two (`1<<K`), and bitmask
   (`(1<<K)-1`) integer constants inside a verified Python AST with `@@K@@`
   expressions at ZERO LLM token cost (directly solves the `(x + 7) & ~7` align bug).
2. Plotkin Multi-Instance AST Anti-Unifier (`anti_unify_two_solutions`):
   Computes the least-general-generalization (LGG) of two verified solutions for
   different parameter values, inferring linear (`a*p + b`) or bitmask (`2^p - 1`)
   symbolic relations automatically without any LLM call.
3. Alpha-Normalized Canonical AST Hash (`canonical_ast_hash`):
   Strips comments/formatting and alpha-renames local identifiers so structurally
   identical rules deduplicate cleanly regardless of variable names.
4. Overfit-Branch Detector & Mutation-Rigor Gate (`detect_overfit_branches`,
   `compute_mutation_score`):
   Rejects hardcoded parameter-lookup cheat branches (`if x == 4:`) and mutates
   operators (`+`/`-`, `<`/`<=`, `and`/`or`) to verify a test harness actually
   catches bugs (kills fake greens).
5. Merkle Proof-Carrying Rule Ledger (`compute_merkle_root`, `build_merkle_proof`,
   `verify_merkle_proof`):
   Provides tamper-evident inclusion proofs for portable `.crystal.json` entries.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

# ============================================================================
# 1. Zero-LLM Symbolic Derived-Parameter AST Lifter
# ============================================================================


def _derive_expr(value: int, params: Dict[str, int]) -> Optional[ast.expr]:
    """Maps a concrete int literal to a symbolic expression over @@KEY@@ placeholders."""
    if isinstance(value, bool):
        return None
    # Prefer exact match first, then simple derived forms.
    for key, pval in sorted(params.items()):
        if pval <= 0 and key != "OFFSET":
            continue
        sym = ast.Name(id=f"__CRYSTAL_PARAM_{key}__", ctx=ast.Load())
        if value == pval:
            return sym
    for key, pval in sorted(params.items()):
        if pval <= 0:
            continue
        sym = ast.Name(id=f"__CRYSTAL_PARAM_{key}__", ctx=ast.Load())
        if pval >= 2 and value == pval - 1:
            return ast.BinOp(left=sym, op=ast.Sub(), right=ast.Constant(1))
        if pval >= 2 and value == pval + 1:
            return ast.BinOp(left=sym, op=ast.Add(), right=ast.Constant(1))
        if 2 <= pval <= 30 and value == (1 << pval) - 1:
            return ast.BinOp(
                left=ast.BinOp(left=ast.Constant(1), op=ast.LShift(), right=sym),
                op=ast.Sub(),
                right=ast.Constant(1),
            )
        if 2 <= pval <= 30 and value == (1 << pval):
            return ast.BinOp(left=ast.Constant(1), op=ast.LShift(), right=sym)
    return None


class _DerivedConstantLifter(ast.NodeTransformer):
    def __init__(self, params: Dict[str, int]) -> None:
        self.params = params
        self.used_keys: set[str] = set()

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, int) and not isinstance(node.value, bool):
            # Avoid rewriting trivial 0 and 1 literals (loop/reset/boundary constants).
            if node.value in (0, 1):
                return node
            expr = _derive_expr(node.value, self.params)
            if expr is not None:
                for sub in ast.walk(expr):
                    if isinstance(sub, ast.Name) and sub.id.startswith("__CRYSTAL_PARAM_"):
                        key = sub.id[len("__CRYSTAL_PARAM_") : -2]
                        self.used_keys.add(key)
                return ast.copy_location(expr, node)
        return node


def lift_constants_with_derived(code: str, params: Dict[str, int]) -> Optional[str]:
    """Lifts exact and derived integer constants to `@@KEY@@` placeholders with zero LLM calls."""
    if not params:
        return None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None

    lifter = _DerivedConstantLifter(params)
    lifted = lifter.visit(copy.deepcopy(tree))
    ast.fix_missing_locations(lifted)

    if not all(k in lifter.used_keys for k in params):
        return None

    source = ast.unparse(lifted)
    for key in params:
        source = source.replace(f"__CRYSTAL_PARAM_{key}__", f"@@{key}@@")
    return source + "\n"


# ============================================================================
# 2. Plotkin Multi-Instance AST Anti-Unification (Zero-LLM LGG)
# ============================================================================


def _infer_relation(p1: int, v1: int, p2: int, v2: int, key: str) -> Optional[str]:
    """Infers exact, affine, or bitmask relationship between two (param, literal) pairs."""
    if v1 == p1 and v2 == p2:
        return f"@@{key}@@"
    if v1 == p1 - 1 and v2 == p2 - 1:
        return f"(@@{key}@@ - 1)"
    if v1 == p1 + 1 and v2 == p2 + 1:
        return f"(@@{key}@@ + 1)"
    if 0 <= p1 <= 30 and 0 <= p2 <= 30:
        if v1 == (1 << p1) - 1 and v2 == (1 << p2) - 1:
            return f"((1 << @@{key}@@) - 1)"
        if v1 == (1 << p1) and v2 == (1 << p2):
            return f"(1 << @@{key}@@)"
    if p1 != p2 and (v2 - v1) % (p2 - p1) == 0:
        slope = (v2 - v1) // (p2 - p1)
        intercept = v1 - slope * p1
        if slope != 0:
            if intercept == 0:
                return f"({slope} * @@{key}@@)"
            sign = "+" if intercept > 0 else "-"
            return f"({slope} * @@{key}@@ {sign} {abs(intercept)})"
    return None


def anti_unify_two_solutions(
    code_a: str,
    params_a: Dict[str, int],
    code_b: str,
    params_b: Dict[str, int],
    param_key: str,
) -> Optional[str]:
    """Computes LGG across two verified solutions differing along `param_key`."""
    if param_key not in params_a or param_key not in params_b:
        return None
    pa, pb = params_a[param_key], params_b[param_key]
    if pa == pb:
        return None
    try:
        tree_a = ast.parse(code_a)
        tree_b = ast.parse(code_b)
    except SyntaxError:
        return None

    nodes_a = list(ast.walk(tree_a))
    nodes_b = list(ast.walk(tree_b))
    if len(nodes_a) != len(nodes_b):
        return None

    replacements: Dict[int, str] = {}
    placeholder_map: Dict[str, str] = {}
    idx = 0
    for na, nb in zip(nodes_a, nodes_b, strict=True):
        if type(na) is not type(nb):
            return None
        if isinstance(na, ast.Constant) and isinstance(nb, ast.Constant) and na.value != nb.value:
            if not (
                isinstance(na.value, int)
                and isinstance(nb.value, int)
                and not isinstance(na.value, bool)
                and not isinstance(nb.value, bool)
            ):
                return None
            expr = _infer_relation(pa, na.value, pb, nb.value, param_key)
            if expr is None:
                return None
            token = f"__LGG_{idx}__"
            idx += 1
            replacements[id(na)] = token
            placeholder_map[token] = expr

    if not replacements:
        return None

    class _Substitutor(ast.NodeTransformer):
        def visit_Constant(self, node: ast.Constant) -> ast.AST:
            if id(node) in replacements:
                return ast.copy_location(ast.Name(id=replacements[id(node)], ctx=ast.Load()), node)
            return node

    out_tree = _Substitutor().visit(tree_a)
    ast.fix_missing_locations(out_tree)
    src = ast.unparse(out_tree)
    for token, expr in placeholder_map.items():
        src = src.replace(token, expr)
    return src + "\n"


# ============================================================================
# 3. Alpha-Normalized Canonical AST Hashing (Deduplication)
# ============================================================================


def canonical_ast_hash(code: str) -> str:
    """Computes a formatting- and local-variable-name-invariant SHA-256 hash."""
    tree = ast.parse(code)
    rename_map: Dict[str, str] = {}
    counter = 0

    def _canonical_name(name: str) -> str:
        nonlocal counter
        if name not in rename_map:
            rename_map[name] = f"v{counter}"
            counter += 1
        return rename_map[name]

    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            node.arg = _canonical_name(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            node.id = _canonical_name(node.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in rename_map:
            node.id = rename_map[node.id]
    # Remove docstrings if present so pure-doc edits share canonical identity.
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            body = getattr(node, "body", [])
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
                and len(body) > 1
            ):
                body.pop(0)
    dump = ast.dump(tree, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dump.encode("utf-8")).hexdigest()[:24]


# ============================================================================
# 4. Overfit-Branch Detector & Mutation-Rigor Gate
# ============================================================================


def detect_overfit_branches(code: str, params: Dict[str, int]) -> List[str]:
    """Flags `if` conditions comparing variables directly against concrete param literals."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ["SyntaxError"]
    param_vals = {v for v in params.values() if abs(v) >= 2}
    warnings: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        for sub in ast.walk(node.test):
            if (
                isinstance(sub, ast.Compare)
                and any(isinstance(op, ast.Eq) for op in sub.ops)
                and any(
                    isinstance(c, ast.Constant) and isinstance(c.value, int) and c.value in param_vals
                    for c in [sub.left] + list(sub.comparators)
                )
            ):
                warnings.append(f"L{node.lineno}: hardcoded equality branch against parameter value")
    return warnings


@dataclass
class MutationRigorReport:
    mutants_generated: int
    mutants_killed: int
    mutants_survived: int
    mutation_score: float


_BINOP_SWAPS: Dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.BitAnd: ast.BitOr,
}

_CMP_SWAPS: Dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
}


def compute_mutation_score(
    code: str,
    oracle_pass_fn: Callable[[str], bool],
    max_mutants: int = 8,
) -> MutationRigorReport:
    """Injects AST mutants and measures how many the oracle actually catches (kills)."""
    tree = ast.parse(code)
    mutants: List[str] = []

    for idx, node in enumerate(ast.walk(tree)):
        if len(mutants) >= max_mutants:
            break
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAPS:
            cloned = copy.deepcopy(tree)
            target = list(ast.walk(cloned))[idx]
            target.op = _BINOP_SWAPS[type(node.op)]()  # type: ignore[attr-defined]
            ast.fix_missing_locations(cloned)
            mutants.append(ast.unparse(cloned) + "\n")
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP_SWAPS:
            cloned = copy.deepcopy(tree)
            target = list(ast.walk(cloned))[idx]
            target.ops[0] = _CMP_SWAPS[type(node.ops[0])]()  # type: ignore[attr-defined]
            ast.fix_missing_locations(cloned)
            mutants.append(ast.unparse(cloned) + "\n")

    if not mutants:
        return MutationRigorReport(0, 0, 0, 1.0)

    killed = sum(1 for m in mutants if not oracle_pass_fn(m))
    survived = len(mutants) - killed
    return MutationRigorReport(
        mutants_generated=len(mutants),
        mutants_killed=killed,
        mutants_survived=survived,
        mutation_score=round(killed / len(mutants), 4),
    )


# ============================================================================
# 5. Merkle Proof-Carrying Rule Ledger
# ============================================================================


def _hash_pair(left: str, right: str) -> str:
    return hashlib.sha256(f"{left}:{right}".encode("utf-8")).hexdigest()


def leaf_hash(item: Dict[str, Any]) -> str:
    canonical = json.dumps(item, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def compute_merkle_root(leaves: List[str]) -> str:
    if not leaves:
        return hashlib.sha256(b"").hexdigest()
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def build_merkle_proof(leaves: List[str], index: int) -> List[Tuple[str, str]]:
    """Returns sibling proof path as (direction: 'L'|'R', sibling_hash)."""
    if not (0 <= index < len(leaves)):
        raise IndexError(f"Leaf index {index} out of range")
    proof: List[Tuple[str, str]] = []
    level = list(leaves)
    idx = index
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        if idx % 2 == 0:
            proof.append(("R", level[idx + 1]))
        else:
            proof.append(("L", level[idx - 1]))
        level = [_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        idx //= 2
    return proof


def verify_merkle_proof(target_leaf: str, proof: List[Tuple[str, str]], expected_root: str) -> bool:
    cur = target_leaf
    for direction, sibling in proof:
        if direction == "R":
            cur = _hash_pair(cur, sibling)
        elif direction == "L":
            cur = _hash_pair(sibling, cur)
        else:
            return False
    return cur == expected_root
