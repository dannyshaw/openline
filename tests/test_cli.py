"""Tests for openline.cli — config and send commands via CliRunner."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from openline import settings
from openline.cli import app

runner = CliRunner()


def _patch_paths(tmp_path: Path):
    settings_dir = tmp_path / ".openline"
    settings_file = settings_dir / "settings.json"
    return patch.multiple(
        settings,
        SETTINGS_DIR=settings_dir,
        SETTINGS_FILE=settings_file,
    )


class TestConfigCommand:
    def test_list_all_defaults(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = runner.invoke(app, ["config"])
        assert result.exit_code == 0
        assert "model" in result.output

    def test_get_single_key(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = runner.invoke(app, ["config", "model"])
        assert result.exit_code == 0
        assert "sonnet" in result.output

    def test_set_and_get(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            r1 = runner.invoke(app, ["config", "model", "opus"])
            assert r1.exit_code == 0
            r2 = runner.invoke(app, ["config", "model"])
            assert "opus" in r2.output

    def test_set_numeric_value(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            r1 = runner.invoke(app, ["config", "budget", "5.0"])
            assert r1.exit_code == 0
            saved = json.loads((tmp_path / ".openline" / "settings.json").read_text())
            assert saved["budget"] == 5.0

    def test_unknown_key(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = runner.invoke(app, ["config", "nonexistent"])
        assert result.exit_code == 1

    def test_set_unknown_key(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = runner.invoke(app, ["config", "fake_key", "val"])
        assert result.exit_code == 1

    def test_token_masked_in_list(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            d = tmp_path / ".openline"
            d.mkdir(parents=True)
            (d / "settings.json").write_text(json.dumps({"telegram_token": "1234567890:ABCdef"}))
            result = runner.invoke(app, ["config"])
        assert "1234567890:ABCdef" not in result.output
        assert "12345678..." in result.output


def test_httpx_request_urls_not_logged() -> None:
    # Telegram request URLs contain the bot token.
    assert logging.getLogger("httpx").level >= logging.WARNING


class TestSendCommand:
    def test_missing_token(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = runner.invoke(app, ["send", "hello"])
        assert result.exit_code == 1
        assert "telegram_token" in result.output

    def test_missing_chat_id(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            d = tmp_path / ".openline"
            d.mkdir(parents=True)
            (d / "settings.json").write_text(json.dumps({"telegram_token": "tok123"}))
            result = runner.invoke(app, ["send", "hello"])
        assert result.exit_code == 1
        assert "telegram_chat_id" in result.output
