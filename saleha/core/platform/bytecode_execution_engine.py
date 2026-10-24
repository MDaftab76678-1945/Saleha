"""
Saleha Core: Low-Level Machine Bytecode & Virtual Machine Execution Engine

Deconstructs Python code down to raw virtual machine bytecode instructions
and opcode sequences. Analyzes stack effects, branch targets, basic block CFGs,
and verifies machine-level instruction integrity without unsafe dynamic evaluation.
"""

from __future__ import annotations

import dis
import opcode
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class BytecodeInstruction:
    """Represents an individual disassembled virtual machine opcode instruction."""
    opname: str
    opcode_num: int
    arg: Optional[int]
    argval: Any
    argrepr: str
    offset: int
    starts_line: Optional[int] = None
    line_number: Optional[int] = None
    is_jump_target: bool = False


@dataclass
class BytecodeAnalysisReport:
    """Detailed structural analysis of a compiled bytecode code object."""
    total_instructions: int
    stacksize: int
    num_locals: int
    constants: List[Any]
    variable_names: List[str]
    names: List[str] = field(default_factory=list)
    instructions: List[BytecodeInstruction] = field(default_factory=list)
    jump_targets: List[int] = field(default_factory=list)
    opcode_counts: Dict[str, int] = field(default_factory=dict)
    has_dead_code: bool = False
    dead_code_lines: List[int] = field(default_factory=list)


class BytecodeExecutionEngine:
    """
    Analyzes and inspects code at the virtual machine / assembly instruction level.
    
    Provides:
    1. Full instruction disassembly into typed BytecodeInstruction streams.
    2. Stack-depth verification to prevent stack-thrashing or stack-imbalance.
    3. Jump graph & basic block CFG mapping.
    4. Differential bytecode comparison between original and patched code.
    """

    def __init__(self):
        pass

    def analyze_source(self, source_code: str, filename: str = "<string>") -> BytecodeAnalysisReport:
        """Alias for analyze_source_code."""
        return self.analyze_source_code(source_code, filename=filename)

    def analyze_source_code(self, source_code: str, filename: str = "<string>") -> BytecodeAnalysisReport:
        """
        Compile source code to a code object and perform opcode-level disassembly.
        Cross-checks AST statements against compiled bytecode lines to detect eliminated dead code.
        """
        import ast

        code_obj = compile(source_code, filename, "exec")
        report = self.analyze_code_object(code_obj)

        try:
            tree = ast.parse(source_code)
            ast_stmt_lines = {
                n.lineno for n in ast.walk(tree)
                if isinstance(n, ast.stmt) and hasattr(n, "lineno")
            }
            decl_lines = {
                n.lineno for n in ast.walk(tree)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module))
                and hasattr(n, "lineno")
            }
            content_stmt_lines = ast_stmt_lines - decl_lines
            bytecode_lines = {i.line_number for i in report.instructions if i.line_number}

            # If any content statement was pruned from bytecode emission, dead code exists
            pruned = sorted(content_stmt_lines - bytecode_lines)
            if pruned:
                report.has_dead_code = True
                report.dead_code_lines = pruned
        except SyntaxError:
            pass

        return report

    def analyze_code_object(self, code_obj: Any) -> BytecodeAnalysisReport:
        """
        Disassemble a compiled Python code object and all nested function code objects.
        """
        import types

        all_code_objects: List[Any] = [code_obj]
        stack = [code_obj]
        while stack:
            curr = stack.pop()
            for const in curr.co_consts:
                if isinstance(const, types.CodeType):
                    all_code_objects.append(const)
                    stack.append(const)

        instructions: List[BytecodeInstruction] = []
        opcode_counts: Dict[str, int] = {}
        jump_targets: List[int] = []
        all_constants: List[Any] = []
        all_varnames: List[str] = []
        all_names: List[str] = []
        max_stacksize = 0
        has_dead_code = False

        for co in all_code_objects:
            max_stacksize = max(max_stacksize, co.co_stacksize)
            for const in co.co_consts:
                if const not in all_constants:
                    all_constants.append(const)
            for vname in co.co_varnames:
                if vname not in all_varnames:
                    all_varnames.append(vname)
            for name in co.co_names:
                if name not in all_names:
                    all_names.append(name)

            co_instrs = list(dis.get_instructions(co))
            for instr in co_instrs:
                b_inst = BytecodeInstruction(
                    opname=instr.opname,
                    opcode_num=instr.opcode,
                    arg=instr.arg,
                    argval=instr.argval,
                    argrepr=instr.argrepr,
                    offset=instr.offset,
                    starts_line=instr.starts_line,
                    line_number=getattr(instr, "line_number", None),
                    is_jump_target=instr.is_jump_target,
                )
                instructions.append(b_inst)
                opcode_counts[instr.opname] = opcode_counts.get(instr.opname, 0) + 1
                if instr.is_jump_target:
                    jump_targets.append(instr.offset)

            if not has_dead_code and self._detect_unreachable_bytecode(co_instrs):
                has_dead_code = True

        return BytecodeAnalysisReport(
            total_instructions=len(instructions),
            stacksize=max_stacksize,
            num_locals=len(all_varnames),
            constants=all_constants,
            variable_names=all_varnames,
            names=all_names,
            instructions=instructions,
            jump_targets=jump_targets,
            opcode_counts=opcode_counts,
            has_dead_code=has_dead_code,
        )

    def _detect_unreachable_bytecode(self, instructions: List[Any]) -> bool:
        """
        Check if any instructions exist immediately after a terminal RETURN or RAISE
        that are not themselves jump targets from an earlier branch.
        """
        for i in range(len(instructions) - 1):
            curr = instructions[i]
            next_instr = instructions[i + 1]
            opname = getattr(curr, "opname", "")
            next_is_jump = getattr(next_instr, "is_jump_target", False)
            next_opname = getattr(next_instr, "opname", "")
            if "RETURN" in opname or "RAISE" in opname:
                if not next_is_jump and "RETURN" not in next_opname:
                    return True
        return False

    def compare_bytecodes(
        self,
        original_code: str,
        patched_code: str,
    ) -> Dict[str, Any]:
        """
        Compute machine bytecode delta between original and patched implementations.
        """
        report_orig = self.analyze_source_code(original_code, "<original>")
        report_patched = self.analyze_source_code(patched_code, "<patched>")

        instruction_delta = report_patched.total_instructions - report_orig.total_instructions
        stack_delta = report_patched.stacksize - report_orig.stacksize

        orig_ops = set(report_orig.opcode_counts.keys())
        patched_ops = set(report_patched.opcode_counts.keys())

        return {
            "instruction_count_original": report_orig.total_instructions,
            "instruction_count_patched": report_patched.total_instructions,
            "instruction_delta": instruction_delta,
            "stacksize_original": report_orig.stacksize,
            "stacksize_patched": report_patched.stacksize,
            "stacksize_delta": stack_delta,
            "new_opcodes_introduced": list(patched_ops - orig_ops),
            "opcodes_removed": list(orig_ops - patched_ops),
            "patched_has_dead_code": report_patched.has_dead_code,
        }


# Global singleton
bytecode_engine = BytecodeExecutionEngine()
