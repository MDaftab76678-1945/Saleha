"""
Saleha Core Verification Subsystem Contracts & Typed Protocols.
"""

from __future__ import annotations

from typing import Any, List, Protocol, Tuple, runtime_checkable


@runtime_checkable
class FormalSMTVerifierProtocol(Protocol):
    """Protocol for formal SMT solver verifiers."""
    def verify_function_contract(self, code: str, function_name: str) -> Any:
        """Proves division and index bounds safety for a single function."""
        ...

    def verify_source(self, code: str) -> List[Any]:
        """Proves invariants for all detected functions in the source code."""
        ...


@runtime_checkable
class DifferentiableSMTProtocol(Protocol):
    """Protocol for differentiable hinge-loss bounds simulators."""
    def verify_bounds(
        self,
        predicted_bounds: List[Tuple[float, float]],
        invariant_thresholds: List[float],
    ) -> Any:
        """Computes continuous penalty profiles for discrete bounds violations."""
        ...


@runtime_checkable
class FaultLocalizerProtocol(Protocol):
    """Protocol for Spectrum-Based Fault Localization (SBFL) engines."""
    def localize_faults(self, coverage_data: Any) -> List[Tuple[str, int, float]]:
        """Returns suspicious lines ranked by Tarantula or Ochiai metric."""
        ...
