"""Antigravity IDE & Host Environment Introspection Engine.

Discovers:
- Active Antigravity IDE context and runtime paths.
- Installed Antigravity plugins and skills.
- Installed IDE extensions (Docker, Dev Containers, WSL, Ollama, Python).
- Configured MCP servers (Chrome DevTools, Gemini API Docs, Parallel Search).
- Multi-environment Docker runtime bridge (Windows Docker Desktop, WSL2).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class DockerEnvironmentInfo:
    """Status of Docker across Windows and WSL2 environments."""

    is_installed: bool
    is_daemon_running: bool
    docker_cli_path: Optional[str] = None
    docker_desktop_path: Optional[str] = None
    wsl_distros_with_docker: List[str] = field(default_factory=list)
    preferred_bridge: List[str] = field(default_factory=lambda: ["docker"])


@dataclass
class IDEEnvironmentReport:
    """Comprehensive telemetry report of the active Antigravity IDE environment."""

    ide_name: str
    is_antigravity_ide: bool
    app_data_dir: str
    installed_plugins: List[str]
    installed_extensions: List[str]
    mcp_servers: List[str]
    docker: DockerEnvironmentInfo

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class IDEEnvironmentInspector:
    """Inspects the Antigravity IDE host environment, plugins, MCP servers, and Docker."""

    def __init__(self, user_home: Optional[Path | str] = None) -> None:
        home_str = user_home or os.environ.get("SALEHA_REAL_HOME") or os.path.expanduser("~")
        self.user_home = Path(home_str).resolve()
        self.gemini_dir = self.user_home / ".gemini"
        self.antigravity_ide_dir = self.gemini_dir / "antigravity-ide"
        self.plugins_dir = self.gemini_dir / "config" / "plugins"
        self.mcp_dir = self.antigravity_ide_dir / "mcp"
        self.vscode_ext_dir = self.user_home / ".vscode" / "extensions"

    def is_antigravity_active(self) -> bool:
        """Determines if the process is executing inside the Antigravity IDE."""
        return self.antigravity_ide_dir.exists() or "antigravity" in str(self.gemini_dir).lower()

    def discover_plugins(self) -> List[str]:
        """Discovers all installed Antigravity plugins."""
        if not self.plugins_dir.exists():
            return []
        return sorted([
            p.name for p in self.plugins_dir.iterdir()
            if p.is_dir() and not p.name.startswith(".")
        ])

    def discover_mcp_servers(self) -> List[str]:
        """Discovers all registered Antigravity MCP servers."""
        if not self.mcp_dir.exists():
            return []
        return sorted([
            p.name for p in self.mcp_dir.iterdir()
            if p.is_dir() and not p.name.startswith(".")
        ])

    def discover_extensions(self) -> List[str]:
        """Discovers all installed VS Code / Antigravity editor extensions."""
        if not self.vscode_ext_dir.exists():
            return []
        extensions = []
        for p in self.vscode_ext_dir.iterdir():
            if p.is_dir() and not p.name.startswith("."):
                extensions.append(p.name)
        return sorted(extensions)

    def inspect_docker(self) -> DockerEnvironmentInfo:
        """Inspects Docker availability across Windows native and WSL2 environments."""
        docker_cli = shutil.which("docker")
        desktop_paths = [
            self.user_home / "AppData" / "Local" / "Programs" / "DockerDesktop" / "Docker Desktop.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DockerDesktop" / "Docker Desktop.exe",
            Path("C:/Program Files/Docker/Docker/Docker Desktop.exe"),
        ]
        desktop_path_str = None
        for p in desktop_paths:
            if p and p.exists():
                desktop_path_str = str(p)
                break

        # Check native Docker daemon status
        is_daemon_running = False
        if docker_cli:
            try:
                res = subprocess.run(
                    ["docker", "info"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    encoding="utf-8",
                    errors="replace",
                )
                is_daemon_running = (res.returncode == 0)
            except Exception:
                is_daemon_running = False

        # Check WSL distributions
        wsl_distros = []
        try:
            wsl_res = subprocess.run(
                ["wsl", "-l", "-q"],
                capture_output=True,
                timeout=3,
            )
            if wsl_res.returncode == 0:
                raw_bytes = wsl_res.stdout
                decoded = raw_bytes.decode("utf-16-le", errors="replace") if b"\x00" in raw_bytes else raw_bytes.decode("utf-8", errors="replace")
                distro_lines = [d.strip() for d in decoded.splitlines() if d.strip()]
                for d in distro_lines:
                    try:
                        probe = subprocess.run(
                            ["wsl", "-d", d, "which", "docker"],
                            capture_output=True,
                            timeout=3,
                        )
                        if probe.returncode == 0 and b"docker" in probe.stdout:
                            wsl_distros.append(d)
                    except Exception:
                        pass
        except Exception:
            pass

        # Determine preferred execution bridge
        bridge = ["docker"]
        if not is_daemon_running and wsl_distros:
            bridge = ["wsl", "-d", wsl_distros[0], "docker"]

        return DockerEnvironmentInfo(
            is_installed=bool(docker_cli or desktop_path_str or wsl_distros),
            is_daemon_running=is_daemon_running,
            docker_cli_path=docker_cli,
            docker_desktop_path=desktop_path_str,
            wsl_distros_with_docker=wsl_distros,
            preferred_bridge=bridge,
        )

    def start_docker_desktop(self) -> bool:
        """Launches Docker Desktop executable if installed."""
        docker_info = self.inspect_docker()
        if not docker_info.docker_desktop_path:
            return False

        try:
            subprocess.Popen([docker_info.docker_desktop_path], shell=False)
            return True
        except Exception:
            return False

    def get_full_report(self) -> IDEEnvironmentReport:
        """Generates a complete telemetry report of the host IDE environment."""
        return IDEEnvironmentReport(
            ide_name="Google Antigravity IDE" if self.is_antigravity_active() else "Unknown IDE",
            is_antigravity_ide=self.is_antigravity_active(),
            app_data_dir=str(self.antigravity_ide_dir),
            installed_plugins=self.discover_plugins(),
            installed_extensions=self.discover_extensions(),
            mcp_servers=self.discover_mcp_servers(),
            docker=self.inspect_docker(),
        )


ide_inspector = IDEEnvironmentInspector()
