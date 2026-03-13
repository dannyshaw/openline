"""Settings management — ~/.openline/settings.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SETTINGS_DIR = Path.home() / ".openline"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

DEFAULTS: dict[str, Any] = {
    "telegram_token": "",
    "telegram_chat_id": "",
    "allowed_users": "",
    "dir": ".",
    "chat_prompt": "config/CHAT.md",
    "model": "sonnet",
    "budget": 2.00,
    "session_ttl": 3600,
}


def load() -> dict[str, Any]:
    """Load settings, falling back to defaults for missing keys."""
    settings = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE) as f:
            saved = json.load(f)
        settings.update(saved)
    return settings


def save(settings: dict[str, Any]) -> None:
    """Write settings to disk (strips values that match defaults)."""
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    to_save = {k: v for k, v in settings.items() if v != DEFAULTS.get(k)}
    with open(SETTINGS_FILE, "w") as f:
        json.dump(to_save, f, indent=2)
        f.write("\n")


def resolve(cli_value: Any, key: str, *, is_default: bool) -> Any:
    """Return CLI value if explicitly set, otherwise settings value."""
    if not is_default:
        return cli_value
    return load().get(key, DEFAULTS.get(key))
