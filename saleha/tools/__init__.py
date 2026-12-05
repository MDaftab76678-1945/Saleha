"""Saleha Tools Package.

Exports BaseTool, ToolResult, and tool_registry for all developer and agent tools.
"""

from saleha.tools.ast_inspector import ASTInspectorTool
from saleha.tools.base import BaseTool, ToolRegistry, ToolResult, tool_registry
from saleha.tools.cli_bridge import CLIAnythingBridgeTool
from saleha.tools.cosmic_genesis import CosmicGenesisTool
from saleha.tools.git_status_auditor import GitStatusAuditorTool
from saleha.tools.kuramoto_binding import KuramotoInvariantBindingTool
from saleha.tools.local_runtime_tool import LocalInferenceInfraTool
from saleha.tools.openshell_gate import OpenShellSandboxTool
from saleha.tools.repo_mapper import RepoMapTool
from saleha.tools.spec_workflow import SpecGateTool
from saleha.tools.web_markdown import WebMarkdownIngestTool

# Register built-in tools
tool_registry.register(ASTInspectorTool())
tool_registry.register(GitStatusAuditorTool())
tool_registry.register(CosmicGenesisTool())
tool_registry.register(KuramotoInvariantBindingTool())
tool_registry.register(CLIAnythingBridgeTool())
tool_registry.register(WebMarkdownIngestTool())
tool_registry.register(RepoMapTool())
tool_registry.register(SpecGateTool())
tool_registry.register(OpenShellSandboxTool())
tool_registry.register(LocalInferenceInfraTool())

__all__ = [
    "BaseTool",
    "ToolResult",
    "ToolRegistry",
    "tool_registry",
    "ASTInspectorTool",
    "GitStatusAuditorTool",
    "CosmicGenesisTool",
    "KuramotoInvariantBindingTool",
    "CLIAnythingBridgeTool",
    "WebMarkdownIngestTool",
    "RepoMapTool",
    "SpecGateTool",
    "OpenShellSandboxTool",
    "LocalInferenceInfraTool",
]
