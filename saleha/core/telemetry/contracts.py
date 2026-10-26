"""Typed contracts and protocol specifications for the telemetry and observability subsystem."""
from __future__ import annotations

from typing import Any, ContextManager, Dict, List, Optional, Protocol, runtime_checkable


@runtime_checkable
class SessionTracerProtocol(Protocol):
    """Protocol for hierarchical session and span tracing."""

    def start_span(
        self,
        name: str,
        parent_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Starts a new trace span."""
        ...

    def end_span(
        self,
        span_id: Optional[str] = None,
        status: str = "OK",
        error: Optional[str] = None,
    ) -> Any:
        """Ends the specified span."""
        ...

    def span(
        self,
        name: str,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> ContextManager[Any]:
        """Context manager yielding a trace span."""
        ...

    def export_dict(self) -> Dict[str, Any]:
        """Serializes trace data into a structured dictionary."""
        ...


@runtime_checkable
class AuditLogProtocol(Protocol):
    """Protocol for tamper-evident security and execution audit logging."""

    def record(
        self,
        code: str,
        allowed: bool,
        reason: str = "",
        executed: bool = False,
        success: Optional[bool] = None,
        exit_code: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Records an execution attempt into the audit log."""
        ...

    def recent(self, n: int = 20) -> List[Dict[str, Any]]:
        """Returns the most recent recorded audit events."""
        ...


@runtime_checkable
class TokenAnalyticsProtocol(Protocol):
    """Protocol for tracking LLM token consumption, latency, and economics."""

    def record_invocation(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        response_time_sec: Optional[float] = None,
        model: str = "local",
        reasoning_tokens: int = 0,
        duration_sec: Optional[float] = None,
    ) -> Any:
        """Records an LLM invocation record."""
        ...


@runtime_checkable
class MetricsTrackerProtocol(Protocol):
    """Protocol for structured event logging and metrics tailing."""

    def record(self, event: str, **data: Any) -> None:
        """Appends a structured metrics event."""
        ...

    def tail(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Returns latest N metrics records."""
        ...


@runtime_checkable
class HardwareProfilerProtocol(Protocol):
    """Protocol for hardware resource monitoring (CPU, RAM, Disk, Net, GPU)."""

    def snapshot(self) -> Any:
        """Captures current physical hardware utilization snapshot."""
        ...
