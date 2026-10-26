"""
Saleha Core: Atomic AST Micro-Tokenizer & State Transition Engine.

Compresses Python source code into an ultra-dense sequence of nano-level
state transitions (structural opcodes, scoped symbol integers, and control-flow
markers) to bypass BPE tokenization bloat on small local reasoning models (1.5B–4B).
"""

from __future__ import annotations

import ast
import enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union


class Opcode(int, enum.Enum):
    """Atomic structural bytecode representation for Python AST constructs."""
    MODULE_START = 0x01
    MODULE_END = 0x02
    DEF_FUNC = 0x03
    DEF_CLASS = 0x04
    ASSIGN = 0x05
    RETURN = 0x06
    IF_BRANCH = 0x07
    WHILE_LOOP = 0x08
    FOR_LOOP = 0x09
    CALL = 0x0A
    BINARY_OP = 0x0B
    LOAD_VAR = 0x0C
    LITERAL = 0x0D
    END_BLOCK = 0x0E
    COMPARE = 0x0F
    IMPORT = 0x10
    TRY_BLOCK = 0x11
    EXCEPT_HANDLER = 0x12


@dataclass
class MicroToken:
    """A single atomic state transition token."""
    opcode: int
    sym_id: Optional[int] = None
    aux_data: Any = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "opcode": self.opcode,
            "sym_id": self.sym_id,
            "aux_data": str(self.aux_data) if self.aux_data is not None else None,
        }


class AtomicASTMicroTokenizer:
    """
    Parses Python source code into a dense micro-token state stream
    and a localized integer symbol table.
    """

    def __init__(self) -> None:
        self.symbol_table: Dict[str, int] = {}
        self.reverse_symbols: Dict[int, str] = {}
        self._next_sym_id: int = 1

    def _get_or_create_symbol(self, name: str) -> int:
        if name not in self.symbol_table:
            sid = self._next_sym_id
            self.symbol_table[name] = sid
            self.reverse_symbols[sid] = name
            self._next_sym_id += 1
        return self.symbol_table[name]

    def tokenize_source(self, source_code: str) -> List[MicroToken]:
        """Parses Python source code into an atomic state transition token stream."""
        try:
            tree = ast.parse(source_code)
        except SyntaxError as e:
            raise ValueError(f"Invalid Python syntax in source: {e}") from e

        tokens: List[MicroToken] = [MicroToken(opcode=int(Opcode.MODULE_START))]
        for node in tree.body:
            tokens.extend(self._visit_node(node))
        tokens.append(MicroToken(opcode=int(Opcode.MODULE_END)))
        return tokens

    def _visit_node(self, node: ast.AST) -> List[MicroToken]:
        stream: List[MicroToken] = []

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fname_id = self._get_or_create_symbol(node.name)
            args_count = len(node.args.args)
            stream.append(MicroToken(opcode=int(Opcode.DEF_FUNC), sym_id=fname_id, aux_data=args_count))
            for stmt in node.body:
                stream.extend(self._visit_node(stmt))
            stream.append(MicroToken(opcode=int(Opcode.END_BLOCK)))

        elif isinstance(node, ast.ClassDef):
            cname_id = self._get_or_create_symbol(node.name)
            stream.append(MicroToken(opcode=int(Opcode.DEF_CLASS), sym_id=cname_id))
            for stmt in node.body:
                stream.extend(self._visit_node(stmt))
            stream.append(MicroToken(opcode=int(Opcode.END_BLOCK)))

        elif isinstance(node, (ast.Assign, ast.AugAssign)):
            target_ids = []
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        target_ids.append(self._get_or_create_symbol(target.id))
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                target_ids.append(self._get_or_create_symbol(node.target.id))

            val_tokens = self._visit_expr(node.value)
            primary_id = target_ids[0] if target_ids else None
            stream.append(MicroToken(opcode=int(Opcode.ASSIGN), sym_id=primary_id, aux_data=val_tokens))

        elif isinstance(node, ast.Return):
            val_tokens = self._visit_expr(node.value) if node.value else []
            stream.append(MicroToken(opcode=int(Opcode.RETURN), aux_data=val_tokens))

        elif isinstance(node, ast.If):
            test_tokens = self._visit_expr(node.test)
            stream.append(MicroToken(opcode=int(Opcode.IF_BRANCH), aux_data=test_tokens))
            for stmt in node.body:
                stream.extend(self._visit_node(stmt))
            if node.orelse:
                for stmt in node.orelse:
                    stream.extend(self._visit_node(stmt))
            stream.append(MicroToken(opcode=int(Opcode.END_BLOCK)))

        elif isinstance(node, (ast.For, ast.AsyncFor)):
            iter_tokens = self._visit_expr(node.iter)
            stream.append(MicroToken(opcode=int(Opcode.FOR_LOOP), aux_data=iter_tokens))
            for stmt in node.body:
                stream.extend(self._visit_node(stmt))
            stream.append(MicroToken(opcode=int(Opcode.END_BLOCK)))

        elif isinstance(node, ast.While):
            test_tokens = self._visit_expr(node.test)
            stream.append(MicroToken(opcode=int(Opcode.WHILE_LOOP), aux_data=test_tokens))
            for stmt in node.body:
                stream.extend(self._visit_node(stmt))
            stream.append(MicroToken(opcode=int(Opcode.END_BLOCK)))

        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names]
            stream.append(MicroToken(opcode=int(Opcode.IMPORT), aux_data=",".join(names)))

        elif isinstance(node, ast.Expr):
            stream.extend(self._visit_expr(node.value))

        return stream

    def _visit_expr(self, node: Optional[ast.AST]) -> List[MicroToken]:
        if node is None:
            return []

        if isinstance(node, ast.Name):
            return [MicroToken(opcode=int(Opcode.LOAD_VAR), sym_id=self._get_or_create_symbol(node.id))]

        if isinstance(node, ast.Constant):
            return [MicroToken(opcode=int(Opcode.LITERAL), aux_data=node.value)]

        if isinstance(node, ast.Call):
            func_name = "anonymous_call"
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            func_id = self._get_or_create_symbol(func_name)
            return [MicroToken(opcode=int(Opcode.CALL), sym_id=func_id, aux_data=len(node.args))]

        if isinstance(node, ast.BinOp):
            op_name = type(node.op).__name__
            left_tokens = self._visit_expr(node.left)
            right_tokens = self._visit_expr(node.right)
            return left_tokens + [MicroToken(opcode=int(Opcode.BINARY_OP), aux_data=op_name)] + right_tokens

        if isinstance(node, ast.Compare):
            left_tokens = self._visit_expr(node.left)
            ops = [type(op).__name__ for op in node.ops]
            return left_tokens + [MicroToken(opcode=int(Opcode.COMPARE), aux_data=",".join(ops))]

        if isinstance(node, ast.Attribute):
            return [MicroToken(opcode=int(Opcode.LOAD_VAR), sym_id=self._get_or_create_symbol(node.attr))]

        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            sub_tokens: List[MicroToken] = []
            for elt in node.elts:
                sub_tokens.extend(self._visit_expr(elt))
            return sub_tokens

        return []

    def serialize_to_tensor_ids(self, tokens: List[MicroToken]) -> List[int]:
        """Packs micro-tokens into a compact flat integer sequence ready for embedding."""
        tensor_seq: List[int] = []
        for t in tokens:
            tensor_seq.append(t.opcode)
            if t.sym_id is not None:
                tensor_seq.append(t.sym_id)
            else:
                tensor_seq.append(0)  # null symbol slot
        return tensor_seq

    def compute_compression_stats(self, source_code: str) -> Dict[str, Any]:
        """Computes physical compression efficiency versus standard BPE token estimation."""
        tokens = self.tokenize_source(source_code)
        packed_ids = self.serialize_to_tensor_ids(tokens)
        raw_chars = len(source_code)
        # Standard heuristic: ~4 characters per token in Python code
        bpe_est_tokens = max(1, raw_chars // 4)
        micro_tokens_count = len(tokens)
        compression_ratio = bpe_est_tokens / max(1, micro_tokens_count)

        return {
            "raw_characters": raw_chars,
            "bpe_estimated_tokens": bpe_est_tokens,
            "micro_token_count": micro_tokens_count,
            "packed_tensor_ids": len(packed_ids),
            "symbol_table_size": len(self.symbol_table),
            "compression_ratio": round(compression_ratio, 2),
        }
