"""Tests for openline.scheduler — path building and plist path."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from openline.scheduler import LABEL, LaunchdDaemon


class TestLaunchdDaemon:
    def test_plist_path(self) -> None:
        d = LaunchdDaemon()
        expected = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        assert d._plist_path == expected

    def test_build_path_includes_bin_dir(self) -> None:
        d = LaunchdDaemon()
        path_str = d._build_path("/usr/local/bin/openline")
        dirs = path_str.split(":")
        assert "/usr/local/bin" in dirs

    def test_build_path_includes_standard_dirs(self) -> None:
        d = LaunchdDaemon()
        with patch("shutil.which", return_value=None):
            path_str = d._build_path("/opt/bin/openline")
        dirs = path_str.split(":")
        assert "/opt/bin" in dirs
        assert "/usr/local/bin" in dirs
        assert "/usr/bin" in dirs
        assert "/bin" in dirs

    def test_build_path_includes_claude(self) -> None:
        d = LaunchdDaemon()
        with patch("shutil.which", return_value="/home/user/.local/bin/claude"):
            path_str = d._build_path("/opt/bin/openline")
        dirs = path_str.split(":")
        assert "/home/user/.local/bin" in dirs

    def test_build_path_no_duplicates(self) -> None:
        d = LaunchdDaemon()
        with patch("shutil.which", return_value="/usr/local/bin/claude"):
            path_str = d._build_path("/usr/local/bin/openline")
        dirs = path_str.split(":")
        assert dirs.count("/usr/local/bin") == 1

    def test_is_installed_false_when_no_plist(self, tmp_path: Path) -> None:
        d = LaunchdDaemon()
        with patch.object(type(d), "_plist_path", new_callable=lambda: property(lambda self: tmp_path / "nope.plist")):
            assert d.is_installed() is False
