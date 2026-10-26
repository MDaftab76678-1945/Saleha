"""
Saleha Core Cognitive Subsystem Contracts & Typed Protocols.
"""

from __future__ import annotations

from typing import Any, Dict, List, Protocol, runtime_checkable


@runtime_checkable
class SyntaxGraphProtocol(Protocol):
    """Protocol for syntax and semantic graph structures."""
    nodes: List[Any]
    edges: List[Any]

    def to_tensor_data(self) -> Dict[str, Any]:
        """Converts graph into numeric tensor arrays."""
        ...


@runtime_checkable
class LosslessTreeProtocol(Protocol):
    """Protocol for concrete Lossless Semantic Trees."""
    def to_source(self) -> str:
        """Serializes the syntax tree back to identical source code."""
        ...

    def query(self, selector: str) -> List[Any]:
        """Queries syntax nodes by type or selector."""
        ...


@runtime_checkable
class ContextSlicerProtocol(Protocol):
    """Protocol for CPG context window slicers."""
    def slice_ast(self, code: str, target_symbol: str) -> str:
        """Extracts bounded context slice for prompt budgets."""
        ...
