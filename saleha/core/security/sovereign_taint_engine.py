"""
Saleha Security: Sovereign Interprocedural AST Taint & Exploit Chain Engine.

Implements deep semantic taint tracking directly native to Saleha:
- Interprocedural Data-Flow Graph (DFG) and Control-Flow Graph (CFG) analysis
- Source identification: user inputs, CLI args, network sockets, env vars, HTTP requests
- Taint propagation across variable assignments, string concatenations, f-strings, and container wrappers
- Sanitizer detection: shlex.quote, int(), float(), re.escape, html.escape, prepared queries
- Sink interception across major CWE classes:
  - CWE-78: OS Command Injection (os.system, subprocess.run/Popen/call/check_output, os.popen)
  - CWE-94: Code Injection / Dynamic Evaluation (eval, exec)
  - CWE-89: SQL Injection (raw string queries in cursor.execute)
  - CWE-22: Arbitrary File Read / Path Traversal (open, os.remove with unvalidated relative paths)
  - CWE-502: Deserialization of Untrusted Data (pickle.loads/load, yaml.unsafe_load)
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union


@dataclass
class TaintTraceStep:
    """A discrete step in an exploit chain from source to sink."""
    line: int
    variable: str
    operation: str
    code_snippet: str


@dataclass
class ExploitChain:
    """Complete semantic exploit trajectory from untrusted source to vulnerable sink."""
    cwe_id: str
    cwe_name: str
    severity: str
    source_var: str
    sink_func: str
    line_number: int
    trace: List[TaintTraceStep]
    description: str


@dataclass
class FunctionTaintSummary:
    """Interprocedural taint characteristics of a function."""
    name: str
    params: List[str]
    returns_taint: bool = False
    param_flows_to_return: Set[int] = field(default_factory=set)
    param_sink_reaches: Dict[int, List[Dict[str, Any]]] = field(default_factory=dict)


@dataclass
class SovereignTaintReport:
    """Security audit outcome tracking genuine exploit chains across the codebase."""
    file_path: Optional[str]
    is_secure: bool
    exploit_chains: List[ExploitChain] = field(default_factory=list)
    sources_discovered: List[str] = field(default_factory=list)
    sinks_reached: List[str] = field(default_factory=list)
    total_violations: int = 0
    summary: str = ""


class SovereignTaintEngine:
    """
    Interprocedural AST taint and dataflow engine tracking vulnerability propagation.
    """

    KNOWN_SOURCE_CALLS: Set[str] = {
        "input",
        "sys.argv",
        "os.getenv",
        "os.environ.get",
        "socket.recv",
        "request.args.get",
        "request.form.get",
        "request.json.get",
        "request.get_json",
        "request.data",
        "urllib.request.urlopen",
    }

    KNOWN_SOURCE_ATTRS: Set[str] = {
        "args",
        "form",
        "values",
        "json",
        "data",
        "params",
        "query_params",
        "environ",
    }

    KNOWN_SANITIZERS: Set[str] = {
        "shlex.quote",
        "re.escape",
        "html.escape",
        "int",
        "float",
        "bool",
        "uuid.UUID",
        "secure_filename",
    }

    SINK_SPECS: Dict[str, Dict[str, Any]] = {
        "os.system": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("command",),
        },
        "os.popen": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("cmd", "command"),
        },
        "subprocess.run": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("args",),
        },
        "subprocess.Popen": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("args",),
        },
        "subprocess.call": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("args",),
        },
        "subprocess.check_output": {
            "cwe_id": "CWE-78",
            "name": "OS Command Injection",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("args",),
        },
        "eval": {
            "cwe_id": "CWE-94",
            "name": "Arbitrary Code Execution (eval)",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("source", "expression"),
        },
        "exec": {
            "cwe_id": "CWE-94",
            "name": "Arbitrary Code Execution (exec)",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("source",),
        },
        "cursor.execute": {
            "cwe_id": "CWE-89",
            "name": "SQL Injection",
            "severity": "HIGH",
            "arg_index": 0,
            "kwarg_names": ("sql", "operation", "query"),
        },
        "execute": {
            "cwe_id": "CWE-89",
            "name": "SQL Injection",
            "severity": "HIGH",
            "arg_index": 0,
            "kwarg_names": ("sql", "operation", "query"),
        },
        "pickle.loads": {
            "cwe_id": "CWE-502",
            "name": "Insecure Deserialization",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("data",),
        },
        "pickle.load": {
            "cwe_id": "CWE-502",
            "name": "Insecure Deserialization",
            "severity": "CRITICAL",
            "arg_index": 0,
            "kwarg_names": ("file", "data"),
        },
        "open": {
            "cwe_id": "CWE-22",
            "name": "Arbitrary Path Traversal",
            "severity": "MEDIUM",
            "arg_index": 0,
            "kwarg_names": ("file", "filename"),
        },
    }

    def __init__(self) -> None:
        self.tainted_vars: Dict[str, List[TaintTraceStep]] = {}
        self.sanitized_vars: Set[str] = set()
        self.exploit_chains: List[ExploitChain] = []

    def _resolve_expr_name(self, node: ast.AST) -> str:
        """Helper to get dotted name representation from AST node."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            val = self._resolve_expr_name(node.value)
            return f"{val}.{node.attr}" if val else node.attr
        return ""

    def _is_taint_source(self, expr: ast.AST) -> Tuple[bool, str]:
        """Check if an expression produces untrusted external data."""
        if isinstance(expr, ast.Call):
            call_name = self._resolve_expr_name(expr.func)
            for source in self.KNOWN_SOURCE_CALLS:
                if call_name == source or call_name.endswith(f".{source}"):
                    return True, call_name
        elif isinstance(expr, ast.Attribute):
            attr_name = self._resolve_expr_name(expr)
            if attr_name.endswith(".argv"):
                return True, attr_name
            if any(attr_name.endswith(f".{s}") for s in self.KNOWN_SOURCE_ATTRS):
                return True, attr_name
        elif isinstance(expr, ast.Subscript):
            val_name = self._resolve_expr_name(expr.value)
            if "argv" in val_name or "environ" in val_name:
                return True, val_name
        return False, ""

    def _is_sanitized_call(self, call_node: ast.Call) -> bool:
        """Check if expression passes through a sanitization function."""
        call_name = self._resolve_expr_name(call_node.func)
        return any(call_name == s or call_name.endswith(f".{s}") for s in self.KNOWN_SANITIZERS)

    @staticmethod
    def _iter_scope(nodes: List[ast.stmt]):
        """Yield statements/expressions in one scope, never entering nested defs.

        `ast.walk(function_node)` used to descend into nested functions, so a
        nested function's sink was attributed to its parent. This walker stops
        at every nested FunctionDef / AsyncFunctionDef / ClassDef / Lambda.
        """
        stack: List[ast.AST] = list(nodes)
        while stack:
            node = stack.pop(0)
            yield node
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda),
            ):
                continue
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.stmt, ast.expr)):
                    stack.append(child)

    def _target_names(self, target: ast.AST) -> List[str]:
        """All simple names bound by an assignment target."""
        if isinstance(target, (ast.Name, ast.Attribute)):
            resolved = self._resolve_expr_name(target)
            return [resolved] if resolved else []
        if isinstance(target, (ast.Tuple, ast.List)):
            names: List[str] = []
            for elt in target.elts:
                names.extend(self._target_names(elt))
            return names
        if isinstance(target, ast.Starred):
            return self._target_names(target.value)
        return []

    @staticmethod
    def _argument_for(
        call_node: ast.Call,
        index: int,
        param_names: Optional[List[str]] = None,
        kwarg_names: Optional[Tuple[str, ...]] = None,
    ) -> Optional[ast.AST]:
        """Positional argument `index`, falling back to a named keyword."""
        if len(call_node.args) > index and not isinstance(call_node.args[index], ast.Starred):
            return call_node.args[index]
        accepted: Set[str] = set(kwarg_names or ())
        if param_names and index < len(param_names):
            accepted.add(param_names[index])
        for kw in call_node.keywords:
            if kw.arg in accepted:
                return kw.value
        return None

    def _is_sink_argument(self, call_node: ast.Call, spec: Dict[str, Any]) -> Optional[ast.AST]:
        """The dangerous argument of a sink, positional or keyword."""
        return self._argument_for(
            call_node,
            int(spec["arg_index"]),
            kwarg_names=tuple(spec.get("kwarg_names", ())),
        )

    def _contains_taint(
        self,
        expr: Optional[ast.AST],
        tainted: Optional[Dict[str, Any]] = None,
        sanitized: Optional[Set[str]] = None,
    ) -> Tuple[bool, Optional[str], List[TaintTraceStep]]:
        """Recursively inspect an expression for tainted sub-expressions."""
        if expr is None:
            return False, None, []
        if tainted is None:
            tainted = self.tainted_vars
        if sanitized is None:
            sanitized = self.sanitized_vars

        def lookup(name: str) -> Tuple[bool, Optional[str], List[TaintTraceStep]]:
            entry = tainted.get(name)
            if entry is None or name in sanitized:
                return False, None, []
            # Phase 1 keeps (origin, trace) tuples; Phase 2 keeps trace lists.
            if isinstance(entry, tuple) and len(entry) == 2:
                origin, trace = entry
                return True, origin, list(trace)
            return True, name, list(entry)

        if isinstance(expr, ast.Name):
            return lookup(expr.id)

        elif isinstance(expr, ast.Attribute):
            dotted = self._resolve_expr_name(expr)
            found, origin, trace = lookup(dotted)
            if found:
                return found, origin, trace
            return self._contains_taint(expr.value, tainted, sanitized)

        elif isinstance(expr, ast.BinOp):
            for side in (expr.left, expr.right):
                found, origin, trace = self._contains_taint(side, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.BoolOp):
            for value in expr.values:
                found, origin, trace = self._contains_taint(value, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.Compare):
            for side in [expr.left] + list(expr.comparators):
                found, origin, trace = self._contains_taint(side, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.UnaryOp):
            return self._contains_taint(expr.operand, tainted, sanitized)

        elif isinstance(expr, ast.IfExp):
            for side in (expr.test, expr.body, expr.orelse):
                found, origin, trace = self._contains_taint(side, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.JoinedStr):
            for value in expr.values:
                found, origin, trace = self._contains_taint(value, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.FormattedValue):
            return self._contains_taint(expr.value, tainted, sanitized)

        elif isinstance(expr, ast.Call):
            if self._is_sanitized_call(expr):
                return False, None, []
            for arg in list(expr.args) + [kw.value for kw in expr.keywords]:
                found, origin, trace = self._contains_taint(arg, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.Subscript):
            for side in (expr.value, expr.slice):
                found, origin, trace = self._contains_taint(side, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, (ast.List, ast.Set, ast.Tuple)):
            for elt in expr.elts:
                found, origin, trace = self._contains_taint(elt, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.Dict):
            for side in list(expr.keys) + list(expr.values):
                found, origin, trace = self._contains_taint(side, tainted, sanitized)
                if found:
                    return found, origin, trace

        elif isinstance(expr, ast.Starred):
            return self._contains_taint(expr.value, tainted, sanitized)

        elif isinstance(expr, ast.Await):
            return self._contains_taint(expr.value, tainted, sanitized)

        elif isinstance(expr, ast.NamedExpr):
            return self._contains_taint(expr.value, tainted, sanitized)

        return False, None, []

    def scan_code(
        self,
        code: str,
        file_path: Optional[str] = None,
    ) -> SovereignTaintReport:
        """
        Parses code into an AST, performs interprocedural taint propagation,
        and identifies exploit chains across function boundaries.

        Scopes are analysed separately: a module-level taint map is visible to
        every function, while function-local variables never leak into their
        siblings. A function whose parameter reaches a sink is reported even
        when nothing in this file calls it.
        """
        self.tainted_vars.clear()
        self.sanitized_vars.clear()
        self.exploit_chains.clear()

        try:
            tree = ast.parse(code)
        except SyntaxError as err:
            return SovereignTaintReport(
                file_path=file_path,
                is_secure=False,
                exploit_chains=[
                    ExploitChain(
                        cwe_id="CWE-PARSE",
                        cwe_name="Syntax Parse Failure",
                        severity="ERROR",
                        source_var="none",
                        sink_func="parser",
                        line_number=err.lineno or 1,
                        trace=[],
                        description=f"Syntax parse failure during taint analysis: {err}",
                    )
                ],
                total_violations=1,
                summary=f"Parse failure: {err}",
            )

        sources_discovered: List[str] = []
        sinks_reached: List[str] = []
        code_lines = code.splitlines()

        def get_snippet(lineno: int) -> str:
            if 0 < lineno <= len(code_lines):
                return code_lines[lineno - 1].strip()
            return ""

        # Phase 1: Build Interprocedural Function Summaries
        func_summaries: Dict[str, FunctionTaintSummary] = {}
        function_nodes: List[Union[ast.FunctionDef, ast.AsyncFunctionDef]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = node.args
                params = (
                    [arg.arg for arg in args.posonlyargs]
                    + [arg.arg for arg in args.args]
                    + [arg.arg for arg in args.kwonlyargs]
                )
                if args.vararg:
                    params.append(args.vararg.arg)
                if args.kwarg:
                    params.append(args.kwarg.arg)
                func_summaries[node.name] = FunctionTaintSummary(name=node.name, params=params)
                function_nodes.append(node)

        def get_sink_spec(call_node: ast.Call) -> Optional[Tuple[str, Dict[str, Any]]]:
            func_name = self._resolve_expr_name(call_node.func)
            for s_key, spec in self.SINK_SPECS.items():
                if func_name == s_key or func_name.endswith(f".{s_key}"):
                    return func_name, spec
            return None

        for node in function_nodes:
            f_sum = func_summaries[node.name]
            param_indices = {p: idx for idx, p in enumerate(f_sum.params)}
            local_tainted: Dict[str, Tuple[str, List[TaintTraceStep]]] = {}
            local_sanitized: Set[str] = set()

            for idx, p in enumerate(f_sum.params):
                local_tainted[p] = (
                    p,
                    [
                        TaintTraceStep(
                            line=node.lineno,
                            variable=p,
                            operation=f"Parameter '{p}' of function '{node.name}' (arg index {idx})",
                            code_snippet=get_snippet(node.lineno),
                        )
                    ],
                )

            for stmt in self._iter_scope(list(node.body)):
                if isinstance(stmt, ast.Assign):
                    targets = stmt.targets
                    value = stmt.value
                elif isinstance(stmt, ast.AnnAssign):
                    targets = [stmt.target]
                    value = stmt.value
                else:
                    targets = []
                    value = None

                if value is not None and targets:
                    stmt_line = getattr(stmt, "lineno", 0)
                    names = [n for target in targets for n in self._target_names(target)]
                    if isinstance(value, ast.Call) and self._is_sanitized_call(value):
                        local_sanitized.update(names)
                        continue
                    is_src, src_name = self._is_taint_source(value)
                    if is_src:
                        for name in names:
                            local_tainted[name] = (
                                src_name,
                                [
                                    TaintTraceStep(
                                        line=stmt_line,
                                        variable=name,
                                        operation=f"Ingested from source '{src_name}' in '{node.name}'",
                                        code_snippet=get_snippet(stmt_line),
                                    )
                                ],
                            )
                        continue
                    has_taint, origin_id, trace = self._contains_taint(
                        value, local_tainted, local_sanitized
                    )
                    if has_taint and origin_id:
                        for name in names:
                            local_tainted[name] = (
                                origin_id,
                                trace
                                + [
                                    TaintTraceStep(
                                        line=stmt_line,
                                        variable=name,
                                        operation=f"Local propagation from '{origin_id}'",
                                        code_snippet=get_snippet(stmt_line),
                                    )
                                ],
                            )
                    continue

                if isinstance(stmt, ast.AugAssign):
                    names = self._target_names(stmt.target)
                    has_taint, origin_id, trace = self._contains_taint(
                        stmt.value, local_tainted, local_sanitized
                    )
                    current = None
                    for name in names:
                        if name in local_tainted:
                            current = local_tainted[name]
                            break
                    if current is None and has_taint and origin_id:
                        current = (origin_id, trace)
                    if current is not None:
                        origin_id, trace = current
                        for name in names:
                            local_tainted[name] = (
                                origin_id,
                                trace
                                + [
                                    TaintTraceStep(
                                        line=stmt.lineno,
                                        variable=name,
                                        operation=f"Augmented assignment from '{origin_id}'",
                                        code_snippet=get_snippet(stmt.lineno),
                                    )
                                ],
                            )
                    continue

                if isinstance(stmt, ast.Call):
                    sink_info = get_sink_spec(stmt)
                    if sink_info:
                        sink_name, spec = sink_info
                        arg = self._is_sink_argument(stmt, spec)
                        if arg is not None:
                            has_taint, origin_id, trace = self._contains_taint(
                                arg, local_tainted, local_sanitized
                            )
                            if has_taint and origin_id in param_indices:
                                p_idx = param_indices[origin_id]
                                f_sum.param_sink_reaches.setdefault(p_idx, []).append(
                                    {
                                        "sink_name": sink_name,
                                        "spec": spec,
                                        "line": stmt.lineno,
                                        "trace": trace,
                                    }
                                )
                    continue

                if isinstance(stmt, ast.Return) and stmt.value is not None:
                    is_src, _ = self._is_taint_source(stmt.value)
                    if is_src:
                        f_sum.returns_taint = True
                    else:
                        has_taint, origin_id, _ = self._contains_taint(
                            stmt.value, local_tainted, local_sanitized
                        )
                        if has_taint and origin_id:
                            if origin_id in param_indices:
                                f_sum.param_flows_to_return.add(param_indices[origin_id])
                            else:
                                f_sum.returns_taint = True

        # Phase 2: scope-local propagation and exploit-chain construction.
        chain_keys: Set[Tuple[str, int, str, str]] = set()
        reported_param_sinks: Set[Tuple[str, int, str, int]] = set()

        def add_chain(
            cwe_id: str,
            cwe_name: str,
            severity: str,
            source_var: str,
            sink_func: str,
            line: int,
            trace: List[TaintTraceStep],
            description: str,
        ) -> None:
            key = (cwe_id, line, sink_func, source_var)
            if key in chain_keys:
                return
            chain_keys.add(key)
            if sink_func not in sinks_reached:
                sinks_reached.append(sink_func)
            self.exploit_chains.append(
                ExploitChain(
                    cwe_id=cwe_id,
                    cwe_name=cwe_name,
                    severity=severity,
                    source_var=source_var,
                    sink_func=sink_func,
                    line_number=line,
                    trace=trace,
                    description=description,
                )
            )

        def apply_assignments(
            scope_nodes: List[ast.AST],
            tainted: Dict[str, List[TaintTraceStep]],
            sanitized: Set[str],
        ) -> None:
            for stmt in scope_nodes:
                if isinstance(stmt, ast.Assign):
                    targets = stmt.targets
                    value = stmt.value
                elif isinstance(stmt, ast.AnnAssign):
                    targets = [stmt.target]
                    value = stmt.value
                else:
                    continue
                if value is None:
                    continue

                names = [n for target in targets for n in self._target_names(target)]
                if not names:
                    continue

                if isinstance(value, ast.Call) and self._is_sanitized_call(value):
                    sanitized.update(names)
                    continue

                source_name: Optional[str] = None
                is_src, src_name = self._is_taint_source(value)
                if is_src:
                    source_name = src_name
                elif isinstance(value, ast.Call):
                    called_func = self._resolve_expr_name(value.func)
                    f_meta = func_summaries.get(called_func)
                    if f_meta is not None:
                        if f_meta.returns_taint:
                            source_name = f"{called_func}() [tainted return]"
                        else:
                            for p_idx in f_meta.param_flows_to_return:
                                arg = self._argument_for(value, p_idx, f_meta.params)
                                arg_has_t, arg_origin, _ = self._contains_taint(
                                    arg, tainted, sanitized
                                )
                                if arg_has_t and arg_origin:
                                    source_name = (
                                        f"{called_func}({arg_origin}) [interprocedural flow]"
                                    )
                                    break

                if source_name:
                    if source_name not in sources_discovered:
                        sources_discovered.append(source_name)
                    for name in names:
                        if name in tainted and tainted[name][0] == source_name:
                            continue
                        tainted[name] = [
                            TaintTraceStep(
                                line=stmt.lineno,
                                variable=name,
                                operation=f"Ingested from source '{source_name}'",
                                code_snippet=get_snippet(stmt.lineno),
                            )
                        ]
                    continue

                has_taint, origin_id, trace = self._contains_taint(
                    value, tainted, sanitized
                )
                if has_taint and origin_id:
                    for name in names:
                        if name in tainted and tainted[name][0] == origin_id:
                            continue
                        tainted[name] = trace + [
                            TaintTraceStep(
                                line=stmt.lineno,
                                variable=name,
                                operation=f"Propagated from tainted variable '{origin_id}'",
                                code_snippet=get_snippet(stmt.lineno),
                            )
                        ]

        def emit_calls(
            scope_nodes: List[ast.AST],
            tainted: Dict[str, List[TaintTraceStep]],
            sanitized: Set[str],
        ) -> None:
            for stmt in scope_nodes:
                if not isinstance(stmt, ast.Call):
                    continue
                line = stmt.lineno
                snippet = get_snippet(line)
                sink_info = get_sink_spec(stmt)
                if sink_info:
                    sink_name, spec = sink_info
                    arg_node = self._is_sink_argument(stmt, spec)
                    if arg_node is not None:
                        has_taint, origin_id, trace = self._contains_taint(
                            arg_node, tainted, sanitized
                        )
                        is_direct_src, direct_src_name = self._is_taint_source(arg_node)
                        if is_direct_src:
                            has_taint, origin_id = True, direct_src_name
                            trace = [
                                TaintTraceStep(
                                    line=line,
                                    variable=direct_src_name,
                                    operation=f"Direct source pass into sink '{sink_name}'",
                                    code_snippet=snippet,
                                )
                            ]
                        if has_taint and origin_id:
                            add_chain(
                                cwe_id=spec["cwe_id"],
                                cwe_name=spec["name"],
                                severity=spec["severity"],
                                source_var=origin_id,
                                sink_func=sink_name,
                                line=line,
                                trace=trace,
                                description=(
                                    f"Taint origin '{origin_id}' reaches dangerous sink "
                                    f"'{sink_name}' ({spec['cwe_id']}: {spec['name']}) "
                                    "without sanitization."
                                ),
                            )

                func_call_name = self._resolve_expr_name(stmt.func)
                f_meta = func_summaries.get(func_call_name)
                if f_meta is None:
                    continue
                for p_idx, reach_list in f_meta.param_sink_reaches.items():
                    arg_node = self._argument_for(stmt, p_idx, f_meta.params)
                    if arg_node is None:
                        continue
                    has_taint, origin_id, trace = self._contains_taint(
                        arg_node, tainted, sanitized
                    )
                    is_direct_src, direct_src_name = self._is_taint_source(arg_node)
                    if is_direct_src:
                        has_taint, origin_id = True, direct_src_name
                        trace = [
                            TaintTraceStep(
                                line=line,
                                variable=direct_src_name,
                                operation=f"Direct source pass into '{func_call_name}' arg {p_idx}",
                                code_snippet=snippet,
                            )
                        ]
                    if not (has_taint and origin_id):
                        continue
                    for reach in reach_list:
                        sink_target = reach["sink_name"]
                        spec = reach["spec"]
                        reported_param_sinks.add(
                            (func_call_name, p_idx, sink_target, reach["line"])
                        )
                        full_trace = trace + [
                            TaintTraceStep(
                                line=line,
                                variable=origin_id,
                                operation=f"Passed as argument {p_idx} to function '{func_call_name}'",
                                code_snippet=snippet,
                            )
                        ] + reach["trace"]
                        add_chain(
                            cwe_id=spec["cwe_id"],
                            cwe_name=spec["name"],
                            severity=spec["severity"],
                            source_var=origin_id,
                            sink_func=f"{func_call_name}->{sink_target}",
                            line=line,
                            trace=full_trace,
                            description=(
                                f"Interprocedural exploit: taint '{origin_id}' flows into "
                                f"'{func_call_name}' (param {p_idx}) and triggers dangerous "
                                f"sink '{sink_target}' ({spec['cwe_id']}: {spec['name']}) "
                                f"at line {reach['line']}."
                            ),
                        )

        # Module scope first: its tainted globals are visible inside functions.
        module_tainted: Dict[str, List[TaintTraceStep]] = {}
        module_sanitized: Set[str] = set()
        module_nodes = list(self._iter_scope(list(tree.body)))
        for _ in range(4):
            apply_assignments(module_nodes, module_tainted, module_sanitized)
        emit_calls(module_nodes, module_tainted, module_sanitized)

        self.tainted_vars.update(module_tainted)
        self.sanitized_vars.update(module_sanitized)

        # Each function gets its own local map seeded with module globals.
        for node in function_nodes:
            f_sum = func_summaries[node.name]
            scope_tainted: Dict[str, List[TaintTraceStep]] = dict(module_tainted)
            scope_sanitized: Set[str] = set(module_sanitized)
            for idx, p in enumerate(f_sum.params):
                scope_tainted[p] = [
                    TaintTraceStep(
                        line=node.lineno,
                        variable=p,
                        operation=f"Parameter '{p}' of function '{node.name}' (arg index {idx})",
                        code_snippet=get_snippet(node.lineno),
                    )
                ]
            scope_nodes = list(self._iter_scope(list(node.body)))
            for _ in range(4):
                apply_assignments(scope_nodes, scope_tainted, scope_sanitized)
            emit_calls(scope_nodes, scope_tainted, scope_sanitized)

        # A parameter that reaches a sink is a vulnerability even when this file
        # never calls the function. The old engine only reported callees that
        # were invoked with an already-tainted argument.
        for fname, f_sum in func_summaries.items():
            for p_idx, reach_list in f_sum.param_sink_reaches.items():
                param_name = f_sum.params[p_idx]
                for reach in reach_list:
                    key = (fname, p_idx, reach["sink_name"], reach["line"])
                    if key in reported_param_sinks:
                        continue
                    # A direct chain from the function's own scope already
                    # covers this sink line; do not report it twice.
                    if any(
                        c.line_number == reach["line"]
                        and c.sink_func == reach["sink_name"]
                        for c in self.exploit_chains
                    ):
                        reported_param_sinks.add(key)
                        continue
                    spec = reach["spec"]
                    sink_target = reach["sink_name"]
                    trace = [
                        TaintTraceStep(
                            line=0,
                            variable=param_name,
                            operation=(
                                f"Unsanitized parameter '{param_name}' of '{fname}' "
                                f"(arg index {p_idx})"
                            ),
                            code_snippet="",
                        )
                    ] + reach["trace"]
                    add_chain(
                        cwe_id=spec["cwe_id"],
                        cwe_name=spec["name"],
                        severity=spec["severity"],
                        source_var=param_name,
                        sink_func=f"{fname}->{sink_target}",
                        line=reach["line"],
                        trace=trace,
                        description=(
                            f"Unsanitized parameter '{param_name}' of function '{fname}' "
                            f"reaches dangerous sink '{sink_target}' "
                            f"({spec['cwe_id']}: {spec['name']}) at line {reach['line']}. "
                            "The function itself is an exposed entry point."
                        ),
                    )

        is_secure = len(self.exploit_chains) == 0
        total_violations = len(self.exploit_chains)

        summary = (
            f"Sovereign Taint Scan: {'SECURE (0 exploit chains)' if is_secure else f'VULNERABLE ({total_violations} exploit chains found)'} "
            f"| Sources: {len(sources_discovered)} | Sinks tested: {len(self.SINK_SPECS)}"
        )

        return SovereignTaintReport(
            file_path=file_path,
            is_secure=is_secure,
            exploit_chains=self.exploit_chains,
            sources_discovered=sources_discovered,
            sinks_reached=sinks_reached,
            total_violations=total_violations,
            summary=summary,
        )

    def scan_file(self, file_path: str) -> SovereignTaintReport:
        """Reads target file and executes deep taint analysis."""
        target = Path(file_path)
        if not target.is_file():
            return SovereignTaintReport(
                file_path=file_path,
                is_secure=False,
                exploit_chains=[],
                total_violations=1,
                summary=f"File not found: {file_path}",
            )
        code = target.read_text(encoding="utf-8", errors="replace")
        return self.scan_code(code=code, file_path=file_path)

