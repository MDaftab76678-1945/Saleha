"""Saleha Tools: Cosmic Autonomous Tool Genesis Engine.

World's most advanced self-synthesizing meta-tool. Allows Saleha agents to
autonomously engineer, verify, red-team, and hot-register new domain tools
directly into the live runtime without human intervention.
"""

from __future__ import annotations

import ast
import hashlib
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict

from saleha.core.harness.code_executor import CodeExecutor, ExecutionResult
from saleha.core.rsi.cosmic_rea_engine import (
    CosmicREAEngine,
    SubtaskSpec,
)
from saleha.core.security.safety_patterns import find_blocked_constructs
from saleha.tools.base import BaseTool, ToolResult, tool_registry

# Imports a generated tool may use before it is registered in-process. The
# generated code already ran in a subprocess; this list bounds the second,
# in-process exec that installs the class object.
ALLOWED_IMPORT_ROOTS = {
    "typing",
    "math",
    "json",
    "re",
    "collections",
    "datetime",
    "itertools",
    "functools",
    "saleha",
}


def _restricted_builtins() -> Dict[str, Any]:
    """Builtins available to generated tool code during in-process registration."""
    import builtins

    def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
        root = (name or "").split(".")[0]
        if level != 0 or root not in ALLOWED_IMPORT_ROOTS:
            raise ImportError(f"import of '{name}' is not allowed during registration")
        return builtins.__import__(name, globals, locals, fromlist, level)

    return {
        "__build_class__": builtins.__build_class__,
        "__import__": safe_import,
        "object": object,
        "super": super,
        "staticmethod": staticmethod,
        "classmethod": classmethod,
        "property": property,
        "isinstance": isinstance,
        "issubclass": issubclass,
        "len": len,
        "range": range,
        "enumerate": enumerate,
        "zip": zip,
        "min": min,
        "max": max,
        "sum": sum,
        "abs": abs,
        "int": int,
        "float": float,
        "str": str,
        "bool": bool,
        "list": list,
        "dict": dict,
        "tuple": tuple,
        "set": set,
        "frozenset": frozenset,
        "sorted": sorted,
        "round": round,
        "print": print,
        "Exception": Exception,
        "ValueError": ValueError,
        "TypeError": TypeError,
        "KeyError": KeyError,
        "IndexError": IndexError,
        "RuntimeError": RuntimeError,
        "ZeroDivisionError": ZeroDivisionError,
    }


@dataclass
class GenesisReport:
    """Detailed audit trail for an autonomous tool genesis pass."""

    tool_name: str
    class_name: str
    cycle_id: str
    promoted: bool
    rubric_score: float
    red_team_passed: bool
    execution_exit_code: int
    duration_ms: float
    sha256_hash: str


class CosmicGenesisTool(BaseTool):
    """
    World's most advanced autonomous tool-building engine.
    Ingests an engineering objective, synthesizes an AST-compliant Tool,
    statically red-teams the code, evaluates SERA rubrics, verifies physical assertions,
    and hot-registers the verified tool into Saleha's active runtime.
    """

    name: str = "cosmic_genesis"
    description: str = (
        "Autonomously engineer, red-team, physically test, and hot-register "
        "new specialized tools into Saleha's live runtime."
    )
    parameters: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "tool_name": {
                "type": "string",
                "description": "Unique identifier for the new tool (e.g. 'prime_sieve_tool')",
            },
            "class_name": {
                "type": "string",
                "description": "PascalCase class name inheriting from BaseTool (e.g. 'PrimeSieveTool')",
            },
            "description": {
                "type": "string",
                "description": "Functional capability description of the synthesized tool",
            },
            "source_code": {
                "type": "string",
                "description": "Python source code implementing the BaseTool subclass with execute() method",
            },
            "test_code": {
                "type": "string",
                "description": "Python pytest or assert script verifying tool correctness",
            },
        },
        "required": ["tool_name", "class_name", "description", "source_code"],
    }

    def __init__(self) -> None:
        super().__init__()
        self.rea_engine = CosmicREAEngine()

    def execute(self, **kwargs: Any) -> ToolResult:
        """
        Executes autonomous tool synthesis, static red-team auditing, physical test verification,
        and live runtime registration.
        """
        tool_name = str(kwargs.get("tool_name", "")).strip()
        class_name = str(kwargs.get("class_name", "")).strip()
        source_code = str(kwargs.get("source_code", "")).strip()
        test_code = str(kwargs.get("test_code", "")).strip()

        start_time_ns = time.perf_counter_ns()

        if not tool_name or not class_name or not source_code:
            return ToolResult(
                success=False,
                error="Missing required parameters: tool_name, class_name, and source_code must be non-empty.",
            )

        # 1. Parse and validate syntax
        try:
            tree = ast.parse(source_code)
        except SyntaxError as e:
            return ToolResult(
                success=False,
                error=f"Syntax error in synthesized tool candidate: {e}",
            )

        # 1b. Static safety screen before any execution, and an import
        # allowlist for the in-process registration exec below.
        blocked = find_blocked_constructs(tree)
        if blocked:
            first = blocked[0]
            return ToolResult(
                success=False,
                error=f"Generated tool candidate was blocked: {first.kind} '{first.name}' at line {first.lineno}.",
            )
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                roots = [node.module.split(".")[0]] if node.module else []
            else:
                continue
            for root in roots:
                if root not in ALLOWED_IMPORT_ROOTS:
                    return ToolResult(
                        success=False,
                        error=(
                            f"Generated tool imports '{root}', which is outside the "
                            "registration allowlist."
                        ),
                    )

        # Verify BaseTool inheritance and execute() method presence
        has_class = False
        has_execute = False
        inherits_base = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                has_class = True
                inherits_base = any(
                    (isinstance(base, ast.Name) and base.id == "BaseTool")
                    or (isinstance(base, ast.Attribute) and base.attr == "BaseTool")
                    for base in node.bases
                )
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == "execute":
                        has_execute = True

        if not has_class:
            return ToolResult(
                success=False,
                error=f"Candidate source does not define class '{class_name}'.",
            )
        if not inherits_base:
            return ToolResult(
                success=False,
                error=f"Class '{class_name}' does not inherit from BaseTool.",
            )
        if not has_execute:
            return ToolResult(
                success=False,
                error=f"Class '{class_name}' lacks the required execute() method.",
            )

        # 2. SERA Subtask Decomposition Spec
        subtasks = [
            SubtaskSpec(
                subtask_id=f"st_{tool_name}_definition",
                description=f"Synthesize {tool_name} tool class conforming to universal BaseTool interface",
                acceptance_criteria=[f"Implement class {class_name}", "Provide execute(**kwargs) returning ToolResult"],
                parent_goal=f"Build autonomous {tool_name} tool",
            ),
            SubtaskSpec(
                subtask_id=f"st_{tool_name}_verification",
                description=f"Verify formal assertions and runtime safety for {tool_name}",
                acceptance_criteria=["Zero critical vulnerabilities", "Physical exit code 0"],
                parent_goal=f"Build autonomous {tool_name} tool",
            ),
        ]

        # 3. Independent physical executor function
        def _run_physical_validation() -> ExecutionResult:
            preamble = "from saleha.tools.base import BaseTool, ToolResult\n"
            if not test_code:
                # Basic in-memory execution test
                test_script = (
                    f"{preamble}\n"
                    f"{source_code}\n"
                    f"inst = {class_name}()\n"
                    f"res = inst.execute()\n"
                    f"assert isinstance(res, ToolResult)\n"
                )
            else:
                test_script = f"{preamble}\n{source_code}\n{test_code}\n"

            code_exec = CodeExecutor(timeout=10)
            return code_exec.execute(test_script)

        # 4. Run through COSMIC-REA closed-loop evolution cycle
        cycle_result = self.rea_engine.run_evolution_cycle(
            goal=f"Autonomously synthesize {tool_name}",
            subtasks=subtasks,
            candidate_code=source_code,
            test_executor_fn=_run_physical_validation,
            agent_id="cosmic_genesis_engine",
            resource_id=f"tool_{tool_name}",
        )

        duration_ms = (time.perf_counter_ns() - start_time_ns) / 1_000_000
        code_hash = hashlib.sha256(source_code.encode("utf-8")).hexdigest()

        if not cycle_result.promoted:
            return ToolResult(
                success=False,
                error=(
                    f"Tool candidate rejected during verification: "
                    f"SERA verdict={cycle_result.sera_report.verdict}, "
                    f"RedTeam passed={cycle_result.red_team_report.passed}, "
                    f"Physical exit={cycle_result.sera_report.physical_exit_code}."
                ),
                metadata={
                    "cycle_id": cycle_result.cycle_id,
                    "red_team_vulnerabilities": cycle_result.red_team_report.vulnerabilities_detected,
                    "rubric_score": cycle_result.sera_report.rubric_score,
                },
            )

        # 5. Live Hot-Registration into tool_registry
        registration_error = ""
        registered_live = False
        try:
            scope: Dict[str, Any] = {
                "__builtins__": _restricted_builtins(),
                "__name__": "saleha_generated_tool",
                "BaseTool": BaseTool,
                "ToolResult": ToolResult,
            }
            exec(source_code, scope)  # saleha: allow-exec -- restricted builtins + import allowlist above
            tool_class = scope.get(class_name)
            if tool_class and isinstance(tool_class, type) and issubclass(tool_class, BaseTool):
                tool_instance = tool_class()
                tool_registry.register(tool_instance)
                registered_live = True
            else:
                registration_error = (
                    f"exec did not produce a BaseTool subclass named '{class_name}'"
                )
        except Exception as e:
            registration_error = f"{type(e).__name__}: {e}"

        if not registered_live:
            return ToolResult(
                success=False,
                error=(
                    "Candidate passed verification but live registration failed: "
                    f"{registration_error or 'unknown registration error'}"
                ),
                metadata={
                    "cycle_id": cycle_result.cycle_id,
                    "registered_live": False,
                    "rubric_score": cycle_result.sera_report.rubric_score,
                    "experiment_id": cycle_result.experiment_id,
                },
            )

        report = GenesisReport(
            tool_name=tool_name,
            class_name=class_name,
            cycle_id=cycle_result.cycle_id,
            promoted=registered_live,
            rubric_score=cycle_result.sera_report.rubric_score,
            red_team_passed=cycle_result.red_team_report.passed,
            execution_exit_code=cycle_result.sera_report.physical_exit_code,
            duration_ms=round(duration_ms, 2),
            sha256_hash=code_hash,
        )

        return ToolResult(
            success=True,
            data=asdict(report),
            metadata={
                "registered_live": True,
                "strategy_id": cycle_result.active_strategy.strategy_id,
                "experiment_id": cycle_result.experiment_id,
            },
        )
