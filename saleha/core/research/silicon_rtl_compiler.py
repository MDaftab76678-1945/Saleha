"""Saleha Core: Direct Silicon Hardware RTL/Verilog Synthesizer.

Compiles a restricted class of pure Python mathematical functions into
synthesizable Verilog-2001 modules.

This is not a general Python-to-hardware compiler. A function is accepted only
when its whole body is a docstring plus one return expression built from its
parameters and integer constants. Control flow, local assignment, loops and
unsupported operators are rejected with an error; the previous version
silently dropped them and emitted a module that computed something else.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple, Union


@dataclass
class RTLModuleSpecification:
    """Hardware specification for a synthesized RTL module."""

    module_name: str
    clock_domain: str = "clk"
    reset_domain: str = "rst_n"
    data_width: int = 32
    pipeline_stages: int = 2
    inputs: List[Tuple[str, int]] = field(default_factory=list)
    outputs: List[Tuple[str, int]] = field(default_factory=list)
    verilog_code: str = ""
    # Unset by default: this compiler does not run timing-driven synthesis, so
    # it has no measured frequency to report.
    target_frequency_mhz: Optional[int] = None


_SUPPORTED_BINOPS: Dict[Any, str] = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.BitAnd: "&",
    ast.BitOr: "|",
    ast.BitXor: "^",
    ast.LShift: "<<<",
    ast.RShift: ">>>",
}

_SUPPORTED_CMPOPS: Dict[Any, str] = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
}


class SiliconRTLCompiler:
    """
    Direct AST-to-Silicon hardware compiler.
    Translates a pure Python return expression into a synthesizable,
    two-stage registered Verilog module.
    """

    def __init__(self, data_width: int = 32):
        if not isinstance(data_width, int) or isinstance(data_width, bool) or data_width <= 0:
            raise ValueError("data_width must be a positive integer")
        self.data_width = data_width

    @staticmethod
    def _reject_unsupported(function_name: str, node: ast.AST) -> None:
        raise ValueError(
            f"Function '{function_name}' contains unsupported construct "
            f"'{type(node).__name__}'. Only a docstring and one return "
            "expression are synthesizable by this compiler."
        )

    def compile_function(
        self, python_code: str, module_name: Optional[str] = None
    ) -> RTLModuleSpecification:
        """
        Parse a Python function and generate synthesizable Verilog-2001 RTL.

        Raises ValueError when the function cannot be represented faithfully.
        """
        try:
            tree = ast.parse(python_code)
        except SyntaxError as exc:
            raise ValueError(f"Provided code does not parse: {exc}") from exc

        target_fn: Optional[Union[ast.FunctionDef, ast.AsyncFunctionDef]] = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                target_fn = node
                break

        if target_fn is None:
            raise ValueError("No valid function definition found in provided code.")
        if isinstance(target_fn, ast.AsyncFunctionDef):
            raise ValueError("Async functions are not synthesizable to RTL.")
        if target_fn.args.vararg or target_fn.args.kwarg:
            raise ValueError("Variadic arguments are not synthesizable to RTL.")

        args = [
            arg.arg
            for arg in list(target_fn.args.posonlyargs) + list(target_fn.args.args)
            if arg.arg != "self"
        ]
        if not args:
            raise ValueError("Function must take at least one data input.")
        allowed_names: Set[str] = set(args)

        body = list(target_fn.body)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body = body[1:]

        if not body:
            raise ValueError(
                f"Function '{target_fn.name}' has no return expression to synthesize."
            )
        if len(body) != 1 or not isinstance(body[0], ast.Return):
            for stmt in body:
                if not isinstance(stmt, ast.Return):
                    self._reject_unsupported(target_fn.name, stmt)
            raise ValueError(
                f"Function '{target_fn.name}' must end in exactly one return statement."
            )

        return_stmt = body[0]
        if return_stmt.value is None:
            raise ValueError(
                f"Function '{target_fn.name}' returns nothing; RTL needs a data expression."
            )
        expr_verilog = self._ast_expr_to_verilog(return_stmt.value, allowed_names)

        mod_name = module_name or f"rtl_{target_fn.name}"
        inputs_decl = "\n".join(
            f"    input  wire signed [{self.data_width - 1}:0] i_{arg},"
            for arg in args
        )
        inputs_list = [(f"i_{arg}", self.data_width) for arg in args]
        outputs_list = [("o_data", self.data_width), ("o_valid", 1)]

        verilog_source = f"""// ============================================================================
// Saleha Silicon RTL Compiler: Synthesized Hardware Module
// Module: {mod_name}
// Pipeline Stages: 2 | Data Width: {self.data_width}-bit Signed
// ============================================================================

`timescale 1ns / 1ps

module {mod_name} (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        i_valid,
{inputs_decl}
    output reg         o_ready,
    output reg         o_valid,
    output reg signed [{self.data_width - 1}:0] o_data
);

    // Stage 1 Pipeline Registers
    reg signed [{self.data_width - 1}:0] r_datapath_stage1;
    reg r_valid_stage1;

    // Combinational Datapath Evaluation
    wire signed [{self.data_width - 1}:0] w_computed_result;
    assign w_computed_result = {expr_verilog};

    // Synchronous Pipeline Progression
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            r_datapath_stage1 <= {self.data_width}'sd0;
            r_valid_stage1    <= 1'b0;
            o_data            <= {self.data_width}'sd0;
            o_valid           <= 1'b0;
            o_ready           <= 1'b1;
        end else begin
            // Stage 1
            if (i_valid) begin
                r_datapath_stage1 <= w_computed_result;
                r_valid_stage1    <= 1'b1;
            end else begin
                r_valid_stage1    <= 1'b0;
            end

            // Stage 2 (Output Register)
            o_data  <= r_datapath_stage1;
            o_valid <= r_valid_stage1;
            o_ready <= 1'b1;
        end
    end

endmodule
"""
        return RTLModuleSpecification(
            module_name=mod_name,
            data_width=self.data_width,
            pipeline_stages=2,
            inputs=inputs_list,
            outputs=outputs_list,
            verilog_code=verilog_source.strip(),
            target_frequency_mhz=None,
        )

    def _ast_expr_to_verilog(
        self, node: Optional[ast.AST], allowed_names: Optional[Set[str]] = None
    ) -> str:
        """Translate an AST mathematical expression to a Verilog expression.

        Every node must be understood. There is no fallback: silently emitting
        `32'sd0` for an unsupported node changes the function's meaning.
        """
        if node is None:
            raise ValueError("Cannot translate an empty return expression to RTL.")

        if isinstance(node, ast.Name):
            if allowed_names is not None and node.id not in allowed_names:
                raise ValueError(
                    f"Name '{node.id}' is not a function parameter; local "
                    "variables and globals are not synthesizable."
                )
            return f"i_{node.id}"

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, int):
                raise ValueError(
                    f"Only integer constants are synthesizable; got {node.value!r}."
                )
            return f"{self.data_width}'sd{node.value}"

        if isinstance(node, ast.UnaryOp):
            operand = self._ast_expr_to_verilog(node.operand, allowed_names)
            if isinstance(node.op, ast.USub):
                return f"(-{operand})"
            if isinstance(node.op, ast.UAdd):
                return f"(+{operand})"
            if isinstance(node.op, ast.Invert):
                return f"(~{operand})"
            raise ValueError(
                f"Unary operator '{type(node.op).__name__}' is not synthesizable."
            )

        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or len(node.comparators) != 1:
                raise ValueError("Chained comparisons are not synthesizable.")
            op_symbol = _SUPPORTED_CMPOPS.get(type(node.ops[0]))
            if op_symbol is None:
                raise ValueError(
                    f"Comparison operator '{type(node.ops[0]).__name__}' is not synthesizable."
                )
            left = self._ast_expr_to_verilog(node.left, allowed_names)
            right = self._ast_expr_to_verilog(node.comparators[0], allowed_names)
            return f"({left} {op_symbol} {right})"

        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                op_symbol = "&&"
            elif isinstance(node.op, ast.Or):
                op_symbol = "||"
            else:
                raise ValueError(
                    f"Boolean operator '{type(node.op).__name__}' is not synthesizable."
                )
            parts = [self._ast_expr_to_verilog(v, allowed_names) for v in node.values]
            return "(" + f" {op_symbol} ".join(parts) + ")"

        if isinstance(node, ast.IfExp):
            test = self._ast_expr_to_verilog(node.test, allowed_names)
            body = self._ast_expr_to_verilog(node.body, allowed_names)
            orelse = self._ast_expr_to_verilog(node.orelse, allowed_names)
            return f"({test} ? {body} : {orelse})"

        if isinstance(node, ast.BinOp):
            op_symbol = _SUPPORTED_BINOPS.get(type(node.op))
            if op_symbol is None:
                raise ValueError(
                    f"Binary operator '{type(node.op).__name__}' is not "
                    "synthesizable by this compiler."
                )
            left = self._ast_expr_to_verilog(node.left, allowed_names)
            right = self._ast_expr_to_verilog(node.right, allowed_names)
            return f"({left} {op_symbol} {right})"

        raise ValueError(
            f"Unsupported Python expression for RTL synthesis: {type(node).__name__}."
        )
