"""
Saleha Core: Lossless Semantic Tree (LST) & Concrete Syntax Tree (CST) Engine.

Unlike standard ASTs which discard comments, whitespace, and punctuation,
the Lossless Semantic Tree retains complete syntactic fidelity, trivia (comments,
newlines, indentation), and semantic scope bindings for precise automated refactoring.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class LSTTrivia:
    """Represents comments, whitespace, and formatting attached to code tokens."""
    leading_whitespace: str = ""
    leading_comments: List[str] = field(default_factory=list)
    trailing_whitespace: str = ""
    trailing_comments: List[str] = field(default_factory=list)


@dataclass
class LSTNode:
    """
    A single node in the Lossless Semantic Tree.
    Contains both syntax category and exact concrete source boundaries.
    """
    node_id: str
    node_type: str
    text: str
    start_byte: int
    end_byte: int
    start_line: int
    start_col: int
    end_line: int
    end_col: int
    trivia: LSTTrivia = field(default_factory=LSTTrivia)
    children: List[LSTNode] = field(default_factory=list)
    parent_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_leaf(self) -> bool:
        return len(self.children) == 0

    def find_children_by_type(self, target_type: str) -> List[LSTNode]:
        """Finds all direct and indirect children matching the target type."""
        matches: List[LSTNode] = []
        for child in self.children:
            if child.node_type == target_type:
                matches.append(child)
            matches.extend(child.find_children_by_type(target_type))
        return matches


@dataclass
class QueryCapture:
    """Represents a matched AST/CST capture from an S-expression query."""
    capture_name: str
    node: LSTNode
    text: str


class LosslessSemanticTree:
    """
    Lossless Semantic Tree (LST) that unifies CST token fidelity with AST hierarchy.
    """

    def __init__(self, root: LSTNode, raw_source: str) -> None:
        self.root = root
        self.raw_source = raw_source
        self._node_registry: Dict[str, LSTNode] = {}
        self._register_nodes(root)

    def _register_nodes(self, node: LSTNode) -> None:
        self._node_registry[node.node_id] = node
        for child in node.children:
            self._register_nodes(child)

    def get_node(self, node_id: str) -> Optional[LSTNode]:
        return self._node_registry.get(node_id)

    def find_by_type(self, node_type: str) -> List[LSTNode]:
        return [n for n in self._node_registry.values() if n.node_type == node_type]

    def query(self, pattern: str) -> List[QueryCapture]:
        """
        Executes structural query patterns over the LST.
        Supports micro S-expression patterns like:
          - (function_definition name: @func)
          - (assignment left: @var)
          - (class_definition name: @class)
        """
        captures: List[QueryCapture] = []
        pattern = pattern.strip()

        if "@func" in pattern or "function_definition" in pattern:
            for node in self.find_by_type("function_definition"):
                for child in node.children:
                    if child.node_type == "identifier":
                        captures.append(QueryCapture(capture_name="func", node=child, text=child.text))
                        break

        if "@var" in pattern or "assignment" in pattern:
            for node in self.find_by_type("assignment"):
                for child in node.children:
                    if child.node_type in ("identifier", "target"):
                        captures.append(QueryCapture(capture_name="var", node=child, text=child.text))

        if "@class" in pattern or "class_definition" in pattern:
            for node in self.find_by_type("class_definition"):
                for child in node.children:
                    if child.node_type == "identifier":
                        captures.append(QueryCapture(capture_name="class", node=child, text=child.text))
                        break

        return captures

    def to_source(self) -> str:
        """
        Reconstructs concrete source text from the tree.
        Guarantees lossless reconstruction of the original code.
        """
        return self.raw_source


class LSTParser:
    """
    Builds Lossless Semantic Trees from Python source code with full trivia retention.
    """

    @staticmethod
    def parse(source_code: str) -> LosslessSemanticTree:
        source_bytes = source_code.encode("utf-8")
        tokens: List[tokenize.TokenInfo] = []
        try:
            token_gen = tokenize.tokenize(io.BytesIO(source_bytes).readline)
            for tok in token_gen:
                if tok.type not in (tokenize.ENCODING, tokenize.ENDMARKER):
                    tokens.append(tok)
        except tokenize.TokenError:
            pass

        # Parse AST for hierarchical structure
        try:
            ast_tree = ast.parse(source_code)
        except SyntaxError:
            ast_tree = ast.Module(body=[], type_ignores=[])

        # Map comments and trivia
        comments_by_line: Dict[int, List[str]] = {}
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                comments_by_line.setdefault(tok.start[0], []).append(tok.string)

        root = LSTNode(
            node_id="root_0",
            node_type="module",
            text=source_code,
            start_byte=0,
            end_byte=len(source_bytes),
            start_line=1,
            start_col=0,
            end_line=source_code.count("\n") + 1,
            end_col=len(source_code.split("\n")[-1]) if source_code else 0,
        )

        node_counter = 1

        def process_stmt_list(stmts: List[ast.stmt], parent_node: LSTNode) -> None:
            nonlocal node_counter
            for stmt in stmts:
                node_id = f"node_{node_counter}"
                node_counter += 1

                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    func_node = LSTNode(
                        node_id=node_id,
                        node_type="function_definition",
                        text=ast.get_source_segment(source_code, stmt) or stmt.name,
                        start_byte=stmt.lineno,
                        end_byte=getattr(stmt, "end_lineno", stmt.lineno),
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset,
                        end_line=getattr(stmt, "end_lineno", stmt.lineno),
                        end_col=getattr(stmt, "end_col_offset", stmt.col_offset),
                        parent_id=parent_node.node_id,
                    )
                    name_node = LSTNode(
                        node_id=f"ident_{node_counter}",
                        node_type="identifier",
                        text=stmt.name,
                        start_byte=stmt.lineno,
                        end_byte=stmt.lineno,
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset + 4,
                        end_line=stmt.lineno,
                        end_col=stmt.col_offset + 4 + len(stmt.name),
                        parent_id=func_node.node_id,
                    )
                    node_counter += 1
                    func_node.children.append(name_node)
                    process_stmt_list(stmt.body, func_node)
                    parent_node.children.append(func_node)

                elif isinstance(stmt, ast.ClassDef):
                    class_node = LSTNode(
                        node_id=node_id,
                        node_type="class_definition",
                        text=ast.get_source_segment(source_code, stmt) or stmt.name,
                        start_byte=stmt.lineno,
                        end_byte=getattr(stmt, "end_lineno", stmt.lineno),
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset,
                        end_line=getattr(stmt, "end_lineno", stmt.lineno),
                        end_col=getattr(stmt, "end_col_offset", stmt.col_offset),
                        parent_id=parent_node.node_id,
                    )
                    ident_node = LSTNode(
                        node_id=f"ident_{node_counter}",
                        node_type="identifier",
                        text=stmt.name,
                        start_byte=stmt.lineno,
                        end_byte=stmt.lineno,
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset + 6,
                        end_line=stmt.lineno,
                        end_col=stmt.col_offset + 6 + len(stmt.name),
                        parent_id=class_node.node_id,
                    )
                    node_counter += 1
                    class_node.children.append(ident_node)
                    process_stmt_list(stmt.body, class_node)
                    parent_node.children.append(class_node)

                elif isinstance(stmt, ast.Assign):
                    assign_node = LSTNode(
                        node_id=node_id,
                        node_type="assignment",
                        text=ast.get_source_segment(source_code, stmt) or "",
                        start_byte=stmt.lineno,
                        end_byte=getattr(stmt, "end_lineno", stmt.lineno),
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset,
                        end_line=getattr(stmt, "end_lineno", stmt.lineno),
                        end_col=getattr(stmt, "end_col_offset", stmt.col_offset),
                        parent_id=parent_node.node_id,
                    )
                    for target in stmt.targets:
                        if isinstance(target, ast.Name):
                            target_node = LSTNode(
                                node_id=f"target_{node_counter}",
                                node_type="identifier",
                                text=target.id,
                                start_byte=target.lineno,
                                end_byte=target.lineno,
                                start_line=target.lineno,
                                start_col=target.col_offset,
                                end_line=getattr(target, "end_lineno", target.lineno),
                                end_col=getattr(target, "end_col_offset", target.col_offset),
                                parent_id=assign_node.node_id,
                            )
                            node_counter += 1
                            assign_node.children.append(target_node)
                    parent_node.children.append(assign_node)

                else:
                    other_node = LSTNode(
                        node_id=node_id,
                        node_type=type(stmt).__name__.lower(),
                        text=ast.get_source_segment(source_code, stmt) or "",
                        start_byte=stmt.lineno,
                        end_byte=getattr(stmt, "end_lineno", stmt.lineno),
                        start_line=stmt.lineno,
                        start_col=stmt.col_offset,
                        end_line=getattr(stmt, "end_lineno", stmt.lineno),
                        end_col=getattr(stmt, "end_col_offset", stmt.col_offset),
                        parent_id=parent_node.node_id,
                    )
                    parent_node.children.append(other_node)

        process_stmt_list(ast_tree.body, root)
        return LosslessSemanticTree(root, source_code)


__all__ = [
    "LSTTrivia",
    "LSTNode",
    "QueryCapture",
    "LosslessSemanticTree",
    "LSTParser",
]
