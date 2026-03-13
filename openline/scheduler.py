"""launchd KeepAlive daemon for the chat bot."""

from __future__ import annotations

import plistlib
import shutil
import subprocess
from pathlib import Path

from openline import settings

LABEL = "com.openline.chat"
LOG_DIR = settings.SETTINGS_DIR / "logs"


class LaunchdDaemon:
    """macOS launchd KeepAlive user agent for openline chat."""

    @property
    def _plist_path(self) -> Path:
        return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"

    def install(self, openline_bin: str) -> str:
        """Install as a KeepAlive launchd daemon."""
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        path_str = self._build_path(openline_bin)

        plist: dict = {
            "Label": LABEL,
            "ProgramArguments": [openline_bin, "chat"],
            "KeepAlive": True,
            "EnvironmentVariables": {
                "PATH": path_str,
                "HOME": str(Path.home()),
            },
            "StandardOutPath": str(LOG_DIR / "chat.log"),
            "StandardErrorPath": str(LOG_DIR / "chat.log"),
            "RunAtLoad": True,
        }

        if self.is_installed():
            self._unload()

        self._plist_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._plist_path, "wb") as f:
            plistlib.dump(plist, f)

        self._load()

        return (
            f"Installed launchd daemon: {self._plist_path}\n"
            f"  Mode: KeepAlive (restarts on crash)\n"
            f"  Log: {LOG_DIR / 'chat.log'}"
        )

    def uninstall(self) -> str:
        """Remove the launchd daemon."""
        if not self._plist_path.exists():
            return "No launchd daemon found."
        self._unload()
        self._plist_path.unlink()
        return f"Removed launchd daemon: {self._plist_path}"

    def is_installed(self) -> bool:
        return self._plist_path.exists()

    def status_lines(self) -> list[str]:
        """Return lines describing current daemon state."""
        lines = []
        if self._plist_path.exists():
            lines.append(f"Daemon: launchd (INSTALLED)")
            lines.append(f"  Plist: {self._plist_path}")
            result = subprocess.run(
                ["launchctl", "list", LABEL],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                lines.append("  Status: LOADED")
                for line in result.stdout.splitlines():
                    line = line.strip()
                    if line.startswith('"PID"') or line.startswith('"LastExitStatus"'):
                        lines.append(f"  {line}")
            else:
                lines.append("  Status: NOT LOADED (will start on next login)")
        else:
            lines.append("Daemon: launchd (NOT INSTALLED)")
        return lines

    def _build_path(self, openline_bin: str) -> str:
        """Build a PATH string that includes openline and claude directories."""
        dirs: list[str] = []
        oh_dir = str(Path(openline_bin).parent)
        if oh_dir not in dirs:
            dirs.append(oh_dir)
        claude_path = shutil.which("claude")
        if claude_path:
            claude_dir = str(Path(claude_path).parent)
            if claude_dir not in dirs:
                dirs.append(claude_dir)
        for d in ["/usr/local/bin", "/usr/bin", "/bin"]:
            if d not in dirs:
                dirs.append(d)
        return ":".join(dirs)

    def _load(self) -> None:
        subprocess.run(["launchctl", "load", str(self._plist_path)], capture_output=True)

    def _unload(self) -> None:
        subprocess.run(["launchctl", "unload", str(self._plist_path)], capture_output=True)
