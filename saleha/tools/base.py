"""Saleha Tools: Universal Tool Contract & Resilient Runtime Interface.

Provides the foundational architecture for all developer, agentic, and
autonomous self-synthesized tools in the Saleha ecosystem:
1. ToolResult: Standardized execution outcome container with telemetry and serialization.
2. BaseTool: Resilient abstract base with:
   - Pre-flight parameter contract validation
   - Circuit breaker failure containment
   - Safe execution isolation with latency tracking
   - Asynchronous execution bridge (async_execute)
   - Model Context Protocol (MCP) schema compliance
3. ToolRegistry: Thread-safe dynamic registry with capability tagging,
   unregistration, and auto-discovery.
"""

from __future__ import annotations

import importlib
import inspect
import os
import pathlib
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ToolResult:
    """Standardized result envelope returned by all Saleha tools."""

    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the result to a JSON-compatible dictionary."""
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata,
        }


@dataclass
class CircuitBreakerState:
    """State tracking for tool failure containment and backoff."""

    failure_count: int = 0
    failure_threshold: int = 5
    recovery_timeout_sec: float = 30.0
    last_failure_time: float = 0.0
    is_open: bool = False

    def record_success(self) -> None:
        """Resets the circuit breaker on successful execution."""
        self.failure_count = 0
        self.is_open = False

    def record_failure(self) -> None:
        """Records a failure and trips the breaker if threshold is exceeded."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.is_open = True

    def can_execute(self) -> bool:
        """Checks if tool execution is permitted under current circuit status."""
        if not self.is_open:
            return True
        # Check recovery cooldown
        if time.time() - self.last_failure_time > self.recovery_timeout_sec:
            self.is_open = False
            self.failure_count = 0
            return True
        return False


class BaseTool(ABC):
    """
    Abstract base class for all Saleha executable tools.
    Enforces contract validation, circuit-breaking resilience,
    and automatic latency telemetry.
    """

    name: str = ""
    description: str = ""
    parameters: Dict[str, Any] = {}
    tags: List[str] = []

    def __init__(self) -> None:
        if not self.name:
            self.name = self.__class__.__name__
        self._circuit_breaker = CircuitBreakerState()
        self._invocation_count = 0
        self._total_latency_ms = 0.0

    @abstractmethod
    def execute(self, **kwargs: Any) -> ToolResult:
        """Executes the tool with the provided arguments and returns ToolResult."""
        raise NotImplementedError

    def validate_inputs(self, kwargs: Dict[str, Any]) -> Optional[str]:
        """
        Validates arguments against the schema's required parameter declarations.
        Returns an error string if validation fails, or None if valid.
        """
        if not self.parameters or "properties" not in self.parameters:
            return None

        required = self.parameters.get("required", [])
        for req in required:
            if req not in kwargs:
                return f"Missing required parameter '{req}' for tool '{self.name}'."
            val = kwargs[req]
            if val is None or (isinstance(val, str) and not val.strip()):
                return f"Required parameter '{req}' cannot be null or empty."
        return None

    def safe_execute(self, **kwargs: Any) -> ToolResult:
        """
        Safe execution boundary protecting the agent loop:
        1. Checks circuit breaker state.
        2. Validates parameters against declared schema.
        3. Measures execution latency.
        4. Traps unhandled runtime exceptions gracefully into ToolResult.
        """
        if not self._circuit_breaker.can_execute():
            return ToolResult(
                success=False,
                error=(
                    f"Tool '{self.name}' circuit breaker is OPEN due to "
                    f"{self._circuit_breaker.failure_count} consecutive failures. "
                    f"Cooling down."
                ),
                metadata={"circuit_breaker_open": True},
            )

        # Pre-flight input validation
        val_error = self.validate_inputs(kwargs)
        if val_error:
            return ToolResult(success=False, error=val_error)

        start_time_ns = time.perf_counter_ns()
        try:
            result = self.execute(**kwargs)
            duration_ms = (time.perf_counter_ns() - start_time_ns) / 1_000_000

            self._invocation_count += 1
            self._total_latency_ms += duration_ms

            if result.success:
                self._circuit_breaker.record_success()
            else:
                self._circuit_breaker.record_failure()

            result.metadata["latency_ms"] = round(duration_ms, 3)
            result.metadata["invocation_index"] = self._invocation_count
            return result

        except Exception as e:
            duration_ms = (time.perf_counter_ns() - start_time_ns) / 1_000_000
            self._circuit_breaker.record_failure()
            return ToolResult(
                success=False,
                error=f"Unhandled tool crash in '{self.name}' ({e.__class__.__name__}): {e}",
                metadata={
                    "latency_ms": round(duration_ms, 3),
                    "exception_type": e.__class__.__name__,
                },
            )

    async def async_execute(self, **kwargs: Any) -> ToolResult:
        """Asynchronous execution bridge running safe_execute."""
        return self.safe_execute(**kwargs)

    def to_mcp_definition(self) -> Dict[str, Any]:
        """Converts tool to standard Model Context Protocol (MCP) tool schema."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.parameters or {
                "type": "object",
                "properties": {},
            },
            "handler": lambda params: self.safe_execute(**params).to_dict(),
        }

    @property
    def metrics(self) -> Dict[str, Any]:
        """Telemetry metrics for this tool."""
        avg_latency = (
            (self._total_latency_ms / self._invocation_count)
            if self._invocation_count > 0
            else 0.0
        )
        return {
            "invocations": self._invocation_count,
            "avg_latency_ms": round(avg_latency, 3),
            "circuit_breaker_open": self._circuit_breaker.is_open,
            "failures": self._circuit_breaker.failure_count,
        }


class ToolRegistry:
    """Thread-safe central registry and auto-discovery engine for Saleha tools."""

    def __init__(self) -> None:
        self._tools: Dict[str, BaseTool] = {}
        self._lock = threading.RLock()

    def register(self, tool: BaseTool) -> None:
        """Registers a tool instance into the registry."""
        with self._lock:
            self._tools[tool.name] = tool

    def unregister(self, name: str) -> bool:
        """Removes a tool from the registry."""
        with self._lock:
            if name in self._tools:
                del self._tools[name]
                return True
            return False

    def get(self, name: str) -> Optional[BaseTool]:
        """Retrieves a registered tool by name."""
        with self._lock:
            return self._tools.get(name)

    def list_tools(self, tag: Optional[str] = None) -> List[BaseTool]:
        """
        Returns a list of all registered tools, optionally filtered by tag.
        """
        with self._lock:
            if not tag:
                return list(self._tools.values())
            return [t for t in self._tools.values() if tag in t.tags]

    def clear(self) -> None:
        """Clears all tools from registry."""
        with self._lock:
            self._tools.clear()

    def auto_discover(self, tools_dir: Optional[str] = None) -> int:
        """Discovers and registers all BaseTool subclasses in saleha/tools/."""
        if tools_dir is None:
            tools_dir = str(pathlib.Path(__file__).parent)

        count = 0
        with self._lock:
            for file in os.listdir(tools_dir):
                if file.endswith(".py") and not file.startswith("_") and file != "base.py":
                    module_name = file[:-3]
                    try:
                        mod = importlib.import_module(f"saleha.tools.{module_name}")
                        for attr_name in dir(mod):
                            attr = getattr(mod, attr_name)
                            if (
                                inspect.isclass(attr)
                                and issubclass(attr, BaseTool)
                                and attr is not BaseTool
                            ):
                                tool_inst = attr()
                                self.register(tool_inst)
                                count += 1
                    except Exception:
                        continue
        return count


tool_registry = ToolRegistry()
