"""
Saleha Core: Universal Model Context Protocol (MCP) Multi-Platform Hub

Enables seamless bidirectional MCP connectivity across all major AI developer platforms:
- Claude Desktop (`claude_desktop_config.json`)
- Cursor IDE (`.cursor/mcp.json`)
- VS Code (`.vscode/mcp.json` & Claude / Roo / Cline extensions)
- Windsurf Editor (`~/.codeium/windsurf/mcp_config.json`)
- Zed Editor (`~/.config/zed/settings.json`)
- JetBrains / IntelliJ MCP Plugin
- Custom stdio and SSE JSON-RPC 2.0 clients

Maintains pre-configured server adapters for 30+ popular MCP tools and allows
dynamic client/server bridging with Saleha's autonomous agents.
"""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class MCPServerConfig:
    name: str
    description: str
    command: str
    args: List[str]
    env: Dict[str, str] = field(default_factory=dict)
    transport: str = "stdio"  # "stdio" or "sse"
    url: Optional[str] = None
    enabled: bool = True
    category: str = "general"

    def to_standard_dict(self) -> Dict[str, Any]:
        cfg: Dict[str, Any] = {
            "command": self.command,
            "args": self.args
        }
        if self.env:
            cfg["env"] = self.env
        if self.url and self.transport == "sse":
            cfg["url"] = self.url
        return cfg


class UniversalMCPHub:
    """Universal MCP Hub & Multi-Platform Configuration Exporter."""

    SUPPORTED_PLATFORMS = [
        "cursor",
        "claude",
        "gemini",
        "vscode",
        "windsurf",
        "zed",
        "jetbrains",
        "universal"
    ]

    def __init__(self):
        self._servers: Dict[str, MCPServerConfig] = {}
        self._active_connections: Dict[str, Any] = {}
        self._initialize_builtin_servers()

    def register_server(self, server: MCPServerConfig):
        self._servers[server.name] = server

    def get_server(self, name: str) -> Optional[MCPServerConfig]:
        return self._servers.get(name)

    def list_servers(self, category: Optional[str] = None) -> List[MCPServerConfig]:
        if category:
            return [s for s in self._servers.values() if s.category == category]
        return list(self._servers.values())

    def export_config(self, platform: str, output_path: Optional[str] = None) -> Tuple[str, Dict[str, Any]]:
        """Generates tailored platform configuration JSON for the requested editor/agent."""
        platform = platform.lower().strip()
        if platform not in self.SUPPORTED_PLATFORMS:
            platform = "universal"

        # Prepare server dictionary
        servers_map = {
            s.name: s.to_standard_dict()
            for s in self._servers.values()
            if s.enabled
        }

        # Also add Saleha's own sovereign MCP server
        saleha_executable = sys.executable
        servers_map["saleha"] = {
            "command": saleha_executable,
            "args": ["-m", "saleha.core.platform.mcp_server"]
        }

        config_data: Dict[str, Any] = {}

        if platform in ("claude", "gemini"):
            config_data = {
                "mcpServers": servers_map
            }
            default_filename = "gemini_desktop_mcp.json" if platform == "gemini" else "claude_desktop_config.json"

        elif platform == "cursor":
            config_data = {
                "mcpServers": servers_map
            }
            default_filename = ".cursor/mcp.json"

        elif platform == "vscode":
            config_data = {
                "mcp.servers": servers_map
            }
            default_filename = ".vscode/mcp.json"

        elif platform == "windsurf":
            config_data = {
                "mcpServers": servers_map
            }
            default_filename = "windsurf_mcp_config.json"

        elif platform == "zed":
            zed_servers = {}
            for name, cfg in servers_map.items():
                zed_servers[name] = {
                    "command": {
                        "path": cfg["command"],
                        "args": cfg.get("args", [])
                    }
                }
            config_data = {
                "context_servers": zed_servers
            }
            default_filename = "zed_settings.json"

        elif platform == "jetbrains":
            config_data = {
                "jetbrainsMcpServers": servers_map
            }
            default_filename = "jetbrains_mcp_config.json"

        else:  # universal
            config_data = {
                "$schema": "https://modelcontextprotocol.io/schema/mcp-config.json",
                "version": "2.6.0",
                "mcpServers": servers_map
            }
            default_filename = "mcp_config.json"

        json_str = json.dumps(config_data, indent=2)

        target_file = output_path or default_filename
        if output_path:
            parent_dir = Path(target_file).parent
            if parent_dir and not parent_dir.exists():
                parent_dir.mkdir(parents=True, exist_ok=True)
            # Atomic write: a crash mid-write must not leave a half-written
            # config behind (same tmp+replace pattern as task_scheduler).
            tmp_file = Path(str(target_file) + ".tmp")
            with open(tmp_file, "w", encoding="utf-8") as f:
                f.write(json_str)
            tmp_file.replace(target_file)

        return target_file, config_data

    def connect_server(self, name: str) -> Dict[str, Any]:
        """Checks whether a configured MCP server's command can actually be
        launched, and reports honestly what was and wasn't verified.

        Real bug found auditing this module: this used to be a fabrication
        -- its own comment said "Simulated successful handshake" and it
        unconditionally returned success=True/status=connected for any
        registered server name, with zero process spawned and zero JSON-RPC
        exchanged. Confirmed live: connect_server('postgres') reported
        "Successfully initialized MCP connection" with no Postgres instance
        running anywhere. The real CLI caller (`saleha mcp connect`)
        surfaces this return value directly to the user as a green
        checkmark. A full JSON-RPC initialize handshake would mean actually
        running `npx` (network access, package downloads, side effects) --
        disproportionate for a connectivity check -- so this verifies the
        one thing that is both cheap and honest: whether the server's
        launch command actually resolves on this machine's PATH. It does
        not claim the underlying service (a database, an API) is reachable,
        since that would need the full handshake this deliberately avoids.
        """
        server = self.get_server(name)
        if not server:
            return {"success": False, "error": f"MCP server '{name}' not found in registry."}

        resolved = shutil.which(server.command)
        if not resolved:
            return {
                "success": False,
                "server": name,
                "status": "command_not_found",
                "transport": server.transport,
                "error": f"'{server.command}' is not on PATH -- cannot launch '{name}'.",
            }

        self._active_connections[name] = {
            "status": "command_resolved",
            "transport": server.transport,
            "command": resolved,
            "args": server.args
        }
        return {
            "success": True,
            "server": name,
            "status": "command_resolved",
            "transport": server.transport,
            "message": (
                f"'{server.command}' resolves to {resolved} for '{name}' "
                f"({server.description}). This confirms the launch command "
                f"exists -- it does not confirm the underlying service "
                f"(database, API, etc.) is reachable; that needs a real "
                f"JSON-RPC handshake with the running server."
            )
        }

    def _initialize_builtin_servers(self) -> None:
        """Initializes 50+ pre-configured production MCP servers."""
        server_specs = [
            ("filesystem", "Secure workspace local filesystem reader and writer", "npx", ["-y", "@modelcontextprotocol/server-filesystem", "."], "core"),
            ("git", "Local git repository inspector, branch manager and diff generator", "npx", ["-y", "@modelcontextprotocol/server-git"], "developer"),
            ("github", "GitHub repository issues, pull requests, files and CI inspection", "npx", ["-y", "@modelcontextprotocol/server-github"], "developer"),
            ("postgres", "Read-only and analytical PostgreSQL database inspector", "npx", ["-y", "@modelcontextprotocol/server-postgres", "postgresql://localhost/mydb"], "database"),
            ("sqlite", "Local SQLite database table inspection and query execution", "npx", ["-y", "@modelcontextprotocol/server-sqlite", "saleha.db"], "database"),
            ("brave-search", "Real-time web search and live documentation retrieval", "npx", ["-y", "@modelcontextprotocol/server-brave-search"], "search"),
            ("fetch", "HTML web page scraper and clean Markdown text converter", "npx", ["-y", "@modelcontextprotocol/server-fetch"], "web"),
            ("puppeteer", "Headless browser automation, click/fill, and screenshot capture", "npx", ["-y", "@modelcontextprotocol/server-puppeteer"], "web"),
            ("playwright", "Cross-browser Playwright automation, DOM inspection, and tracing", "npx", ["-y", "@playwright/mcp@latest"], "web"),
            ("docker", "Docker container lifecycle, image builder, and log stream inspector", "npx", ["-y", "mcp-server-docker"], "devops"),
            ("sentry", "Application error monitoring, breadcrumbs and stack trace lookup", "npx", ["-y", "@modelcontextprotocol/server-sentry"], "observability"),
            ("slack", "Slack team messaging, channel broadcasts and alert notifications", "npx", ["-y", "@modelcontextprotocol/server-slack"], "productivity"),
            ("discord", "Discord community bot, server channels and webhook sender", "npx", ["-y", "@modelcontextprotocol/server-discord"], "productivity"),
            ("google-drive", "Google Drive file search, text document reader and exporter", "npx", ["-y", "@modelcontextprotocol/server-google-drive"], "productivity"),
            ("memory", "Persistent knowledge graph memory and entity relations store", "npx", ["-y", "@modelcontextprotocol/server-memory"], "ai"),
            ("sequential-thinking", "Dynamic multi-step iterative thinking and reasoning engine", "npx", ["-y", "@modelcontextprotocol/server-sequential-thinking"], "ai"),
            ("time", "Timezone calculations, local time synchronization, and conversions", "npx", ["-y", "@modelcontextprotocol/server-time"], "utilities"),
            ("everything", "Reference MCP server demonstrating all protocol capabilities", "npx", ["-y", "@modelcontextprotocol/server-everything"], "core"),
            ("redis", "Redis cache key inspector, TTL manager, and Pub/Sub listener", "npx", ["-y", "mcp-server-redis", "redis://localhost:6379"], "database"),
            ("qdrant", "Qdrant vector database collection inspector and semantic similarity", "npx", ["-y", "mcp-server-qdrant"], "ai"),
            ("milvus", "Milvus distributed vector database collection search and management", "npx", ["-y", "mcp-server-milvus"], "ai"),
            ("neo4j", "Neo4j graph database Cypher query execution and schema viewer", "npx", ["-y", "mcp-server-neo4j"], "database"),
            ("jira", "Atlassian Jira issue tracker, sprint boards, and ticket triage", "npx", ["-y", "mcp-server-jira"], "productivity"),
            ("linear", "Linear software issue tracker, project milestones, and cycle sync", "npx", ["-y", "mcp-server-linear"], "productivity"),
            ("notion", "Notion workspace search, page creator, and database query engine", "npx", ["-y", "mcp-server-notion"], "productivity"),
            ("kubernetes", "Kubernetes cluster pod, deployment, service, and log inspector", "npx", ["-y", "mcp-server-kubernetes"], "devops"),
            ("gitlab", "GitLab CI/CD pipeline manager, merge requests and repository tools", "npx", ["-y", "mcp-server-gitlab"], "developer"),
            ("aws-kb", "AWS Bedrock Knowledge Base and enterprise semantic cloud search", "npx", ["-y", "mcp-server-aws-kb"], "cloud"),
            ("cloudflare", "Cloudflare DNS, Workers KV, and R2 bucket object manager", "npx", ["-y", "mcp-server-cloudflare"], "cloud"),
            ("obsidian", "Obsidian Markdown personal knowledge vault search and graph link", "npx", ["-y", "mcp-server-obsidian"], "productivity"),
            ("trello", "Trello Kanban boards, list cards, and team task coordinator", "npx", ["-y", "mcp-server-trello"], "productivity"),
            ("notebooklm", "Google NotebookLM notebook, source, and research assistant MCP server", "notebooklm-mcp", [], "ai"),
            ("figma", "Figma design inspection, component tokens, and layout-to-code bridge", "npx", ["-y", "figma-developer-mcp"], "design"),
            ("canva", "Canva design templates, brand assets, and visual export automation", "npx", ["-y", "@canva/mcp-server"], "design"),
            ("vercel", "Vercel deployments, preview URLs, edge logs, and project domains", "npx", ["-y", "@vercel/mcp-adapter"], "cloud"),
            ("netlify", "Netlify site builds, edge functions, blobs, and deploy previews", "npx", ["-y", "@netlify/mcp"], "cloud"),
            ("railway", "Railway services, environment variables, and deployment logs", "npx", ["-y", "@railway/mcp-server"], "cloud"),
            ("supabase", "Supabase Postgres schemas, auth policies, edge functions, and storage", "npx", ["-y", "@supabase/mcp-server-supabase"], "database"),
            ("firebase", "Firebase projects, Firestore rules, Auth, and Hosting management", "npx", ["-y", "firebase-tools@latest", "experimental:mcp"], "cloud"),
            ("context7", "Up-to-date library and framework documentation fetcher for coding agents", "npx", ["-y", "@upstash/context7-mcp"], "developer"),
            ("auth0", "Auth0 tenant applications, RBAC roles, rules, and user management", "npx", ["-y", "@auth0/auth0-mcp-server"], "developer"),
            ("better-stack", "Better Stack uptime monitors, incidents, and structured log search", "npx", ["-y", "@betterstack/mcp-server"], "observability"),
            ("browserbase", "Cloud headless browser sessions, scraping, and visual testing", "npx", ["-y", "@browserbasehq/mcp-server-browserbase"], "web"),
            ("stripe", "Stripe customers, payment intents, subscriptions, and invoice tools", "npx", ["-y", "@stripe/mcp"], "business"),
            ("databricks", "Databricks Unity Catalog, SQL warehouses, and job cluster runs", "npx", ["-y", "@databricks/mcp-server"], "business"),
            ("intercom", "Intercom customer conversations, help articles, and ticket triage", "npx", ["-y", "@intercom/mcp-server"], "business"),
            ("hubspot", "HubSpot CRM contacts, deals, pipelines, and engagement history", "npx", ["-y", "@hubspot/mcp-server"], "business"),
            ("docusign", "DocuSign e-signature envelopes, templates, and signing status", "npx", ["-y", "@docusign/mcp-server"], "productivity"),
            ("dropbox", "Dropbox cloud file search, sharing links, and folder sync", "npx", ["-y", "@dropbox/mcp-server"], "productivity"),
            ("n8n", "n8n workflow automation triggers, executions, and node inspection", "npx", ["-y", "n8n-mcp"], "automation"),
            ("bigquery", "Google BigQuery dataset schemas, SQL queries, and job diagnostics", "npx", ["-y", "@toolbox/mcp-bigquery"], "science"),
            ("pubmed", "PubMed biomedical literature search, abstracts, and citation lookup", "uvx", ["mcp-pubmed"], "science"),
        ]

        for name, desc, cmd, args, cat in server_specs:
            self.register_server(
                MCPServerConfig(
                    name=name,
                    description=desc,
                    command=cmd,
                    args=args,
                    category=cat,
                    transport="stdio",
                    enabled=True
                )
            )


# Global Singleton Universal MCP Hub
mcp_hub = UniversalMCPHub()
