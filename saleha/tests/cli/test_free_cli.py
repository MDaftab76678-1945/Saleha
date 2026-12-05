"""`saleha free`: quota state is shown from the ledger, never guessed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict
from unittest.mock import patch

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.platform.free_tier import QuotaLedger

KEY_VARS = (
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "SALEHA_LOCAL_ONLY",
)

ENABLED: Dict[str, Any] = {"enabled": True, "models": {}}


def _clear_keys(monkeypatch: Any) -> None:
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)


def test_free_status_says_so_when_no_key_is_configured(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _clear_keys(monkeypatch)
    monkeypatch.setenv("SALEHA_FREE_QUOTA_PATH", str(tmp_path / "q.json"))
    with patch("saleha.core.platform.model_provider.get_cloud_settings", return_value=ENABLED):
        invoked = CliRunner().invoke(cli, ["free", "status", "--json"])

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload["configured"] is False
    assert "GROQ_API_KEY" in payload["reason"]


def test_free_status_reports_a_cooling_model_and_an_untried_one(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ledger = QuotaLedger(tmp_path / "q.json")
    ledger.block("cloud_groq/llama-3.3-70b-versatile", 600,
                 "rate limited (429)", status=429)
    _clear_keys(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("SALEHA_FREE_QUOTA_PATH", str(tmp_path / "q.json"))
    with patch("saleha.core.platform.model_provider.get_cloud_settings", return_value=ENABLED):
        invoked = CliRunner().invoke(cli, ["free", "status"])

    assert invoked.exit_code == 0, invoked.output
    assert "cooling until" in invoked.output
    assert "llama-3.3-70b-versatile" in invoked.output
    # The provider's second free model was never tried: it must not be labelled cooling.
    assert "untried" in invoked.output or "next up" in invoked.output


def test_free_status_json_marks_never_tried_as_zero_attempts(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _clear_keys(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("SALEHA_FREE_QUOTA_PATH", str(tmp_path / "q.json"))
    with patch("saleha.core.platform.model_provider.get_cloud_settings", return_value=ENABLED):
        invoked = CliRunner().invoke(cli, ["free", "status", "--json"])

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload["models"]
    assert all(row["attempts"] == 0 for row in payload["models"])
    assert all(row["cooling"] is False for row in payload["models"])


def test_free_reset_clears_recorded_cooldowns(
    tmp_path: Path, monkeypatch: Any
) -> None:
    ledger = QuotaLedger(tmp_path / "q.json")
    ledger.block("cloud_groq/llama-3.3-70b-versatile", 600, "rate limited (429)", status=429)
    ledger.block("cloud_gemini/gemini-3.8-flash", 600, "rate limited (429)", status=429)
    monkeypatch.setenv("SALEHA_FREE_QUOTA_PATH", str(tmp_path / "q.json"))

    invoked = CliRunner().invoke(cli, ["free", "reset", "--endpoint", "cloud_groq", "--json"])

    assert invoked.exit_code == 0, invoked.output
    assert json.loads(invoked.stdout) == {"cleared": 1, "endpoint": "cloud_groq"}
    left = QuotaLedger(tmp_path / "q.json").snapshot()
    assert list(left) == ["cloud_gemini/gemini-3.8-flash"]


def test_free_models_lists_the_priority_and_known_free_ids(monkeypatch: Any) -> None:
    monkeypatch.delenv("SALEHA_FREE_PRIORITY", raising=False)

    invoked = CliRunner().invoke(cli, ["free", "models", "--json"])

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload["priority"][:2] == ["groq", "openrouter"]
    assert "deepseek/deepseek-r1:free" in payload["models"]["cloud_openrouter"]
    # The primary model and whether its key exists are reported separately from
    # the extra free ids; a provider with no key must not read as configured.
    assert payload["primary"]["groq"] == "llama-3.3-70b-versatile"
    assert set(payload["key_set"]) == set(payload["priority"])


def _settings_path(tmp_path: Path) -> str:
    return str(tmp_path / "cloud.json")


def test_free_use_pins_a_model_and_keeps_the_other_choices(
    tmp_path: Path, monkeypatch: Any
) -> None:
    from saleha.core.platform.model_provider import get_cloud_settings, save_cloud_settings

    path = _settings_path(tmp_path)
    save_cloud_settings(True, {"gemini": "gemini-3.8-flash"}, path)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")

    with patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
        invoked = CliRunner().invoke(
            cli, ["free", "use", "groq", "--model", "llama-3.1-8b-instant", "--json"]
        )

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload == {"provider": "groq", "model": "llama-3.1-8b-instant",
                       "key_set": True, "key_env": "GROQ_API_KEY"}
    # The other provider's manual choice survives the write.
    assert get_cloud_settings(path)["models"] == {
        "gemini": "gemini-3.8-flash",
        "groq": "llama-3.1-8b-instant",
    }


def test_free_use_auto_clears_every_override(tmp_path: Path) -> None:
    from saleha.core.platform.model_provider import get_cloud_settings, save_cloud_settings

    path = _settings_path(tmp_path)
    save_cloud_settings(True, {"groq": "llama-3.1-8b-instant"}, path)

    with patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
        invoked = CliRunner().invoke(cli, ["free", "use", "auto", "--json"])

    assert invoked.exit_code == 0, invoked.output
    assert json.loads(invoked.stdout) == {"mode": "auto", "models": {}}
    assert get_cloud_settings(path)["models"] == {}
    # The switch itself is untouched: auto only resets model choices.
    assert get_cloud_settings(path)["enabled"] is True


def test_free_use_warns_when_the_chosen_provider_has_no_key(
    tmp_path: Path, monkeypatch: Any
) -> None:
    _clear_keys(monkeypatch)
    path = _settings_path(tmp_path)

    with patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
        invoked = CliRunner().invoke(cli, ["free", "use", "openrouter"])

    assert invoked.exit_code == 0, invoked.output
    assert "OPENROUTER_API_KEY is not set" in invoked.output
    assert "still skipped" in invoked.output


def test_free_use_refuses_an_unknown_provider(tmp_path: Path) -> None:
    path = _settings_path(tmp_path)

    with patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
        invoked = CliRunner().invoke(cli, ["free", "use", "mystery"])

    assert invoked.exit_code != 0
    assert "Unknown provider" in invoked.output
    # Nothing was written on the refused path.
    assert not Path(path).exists()
