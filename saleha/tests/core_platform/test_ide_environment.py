"""Unit tests for IDEEnvironmentInspector and Antigravity IDE host discovery."""

from saleha.core.platform.ide_environment import (
    DockerEnvironmentInfo,
    IDEEnvironmentInspector,
    IDEEnvironmentReport,
    ide_inspector,
)


def test_ide_inspector_detects_antigravity() -> None:
    inspector = IDEEnvironmentInspector()
    is_antigravity = inspector.is_antigravity_active()
    # On this machine, .gemini/antigravity-ide exists
    assert is_antigravity is True


def test_ide_inspector_discovers_plugins_and_extensions() -> None:
    inspector = IDEEnvironmentInspector()
    plugins = inspector.discover_plugins()
    # At least some of the 10 Antigravity plugins should be discovered
    assert isinstance(plugins, list)
    assert len(plugins) > 0
    assert any("plugin" in p or "firebase" in p or "science" in p for p in plugins)

    extensions = inspector.discover_extensions()
    assert isinstance(extensions, list)
    assert any("antigravity" in ext.lower() for ext in extensions)


def test_ide_inspector_discovers_mcp_servers() -> None:
    inspector = IDEEnvironmentInspector()
    mcp_servers = inspector.discover_mcp_servers()
    assert isinstance(mcp_servers, list)
    assert "chrome-devtools-mcp" in mcp_servers or "gemini-api-docs" in mcp_servers or "parallel-search" in mcp_servers


def test_ide_inspector_inspects_docker() -> None:
    inspector = IDEEnvironmentInspector()
    docker_info = inspector.inspect_docker()
    assert isinstance(docker_info, DockerEnvironmentInfo)
    assert docker_info.is_installed is True
    assert docker_info.docker_cli_path is not None
    assert docker_info.docker_desktop_path is not None or len(docker_info.wsl_distros_with_docker) > 0


def test_ide_inspector_full_report() -> None:
    report = ide_inspector.get_full_report()
    assert isinstance(report, IDEEnvironmentReport)
    assert report.is_antigravity_ide is True
    assert "Antigravity" in report.ide_name
    report_dict = report.to_dict()
    assert "installed_plugins" in report_dict
    assert "mcp_servers" in report_dict
    assert "docker" in report_dict
