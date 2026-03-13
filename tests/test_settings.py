"""Tests for openline.settings."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from openline import settings


def _patch_paths(tmp_path: Path):
    """Return a context manager that redirects settings I/O to tmp_path."""
    settings_dir = tmp_path / ".openline"
    settings_file = settings_dir / "settings.json"
    return patch.multiple(
        settings,
        SETTINGS_DIR=settings_dir,
        SETTINGS_FILE=settings_file,
    )


class TestLoad:
    def test_defaults_when_no_file(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            s = settings.load()
        assert s == settings.DEFAULTS

    def test_merges_saved_values(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            d = tmp_path / ".openline"
            d.mkdir()
            (d / "settings.json").write_text(json.dumps({"model": "opus"}))
            s = settings.load()
        assert s["model"] == "opus"
        assert s["budget"] == 2.00  # default preserved

    def test_saved_values_override_defaults(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            d = tmp_path / ".openline"
            d.mkdir()
            (d / "settings.json").write_text(json.dumps({"budget": 5.0}))
            s = settings.load()
        assert s["budget"] == 5.0


class TestSave:
    def test_creates_dir_and_file(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            settings.save({"model": "opus", "budget": 2.00})  # budget == default
            saved = json.loads((tmp_path / ".openline" / "settings.json").read_text())
        assert saved == {"model": "opus"}  # default value stripped

    def test_strips_all_defaults(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            settings.save(dict(settings.DEFAULTS))
            saved = json.loads((tmp_path / ".openline" / "settings.json").read_text())
        assert saved == {}


class TestResolve:
    def test_explicit_cli_wins(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = settings.resolve("opus", "model", is_default=False)
        assert result == "opus"

    def test_falls_back_to_saved(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            d = tmp_path / ".openline"
            d.mkdir()
            (d / "settings.json").write_text(json.dumps({"model": "haiku"}))
            result = settings.resolve("sonnet", "model", is_default=True)
        assert result == "haiku"

    def test_falls_back_to_defaults(self, tmp_path: Path) -> None:
        with _patch_paths(tmp_path):
            result = settings.resolve("sonnet", "model", is_default=True)
        assert result == "sonnet"
