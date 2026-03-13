"""Session management — maps Telegram chat_id to Claude session_id."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field

from openline import settings

log = logging.getLogger(__name__)

SESSIONS_FILE = settings.SETTINGS_DIR / "sessions.json"


@dataclass
class Session:
    """A single chat session."""

    chat_id: int
    session_id: str | None = None
    last_active: float = field(default_factory=time.time)


class SessionManager:
    """Manages chat_id → Session mapping with TTL and persistence."""

    def __init__(self, ttl: int = 3600) -> None:
        self.ttl = ttl
        self._sessions: dict[int, Session] = {}
        self._locks: dict[int, asyncio.Lock] = {}
        self._load()

    def get(self, chat_id: int) -> Session:
        """Get or create a session for a chat."""
        if chat_id not in self._sessions:
            self._sessions[chat_id] = Session(chat_id=chat_id)
        session = self._sessions[chat_id]
        # Check TTL — expire stale sessions
        if session.session_id and (time.time() - session.last_active > self.ttl):
            log.info("Session expired for chat %s (idle %ds)", chat_id, self.ttl)
            session.session_id = None
        return session

    def update(self, chat_id: int, session_id: str | None) -> None:
        """Update session_id and touch last_active."""
        session = self.get(chat_id)
        session.session_id = session_id
        session.last_active = time.time()
        self._save()

    def reset(self, chat_id: int) -> None:
        """Force a fresh session (e.g. /new command)."""
        if chat_id in self._sessions:
            self._sessions[chat_id].session_id = None
            self._sessions[chat_id].last_active = time.time()
            self._save()

    def lock(self, chat_id: int) -> asyncio.Lock:
        """Get a per-chat lock (one query at a time per chat)."""
        if chat_id not in self._locks:
            self._locks[chat_id] = asyncio.Lock()
        return self._locks[chat_id]

    def info(self, chat_id: int) -> dict:
        """Return session info for /status."""
        session = self.get(chat_id)
        idle = int(time.time() - session.last_active) if session.session_id else 0
        ttl_remaining = max(0, self.ttl - idle) if session.session_id else 0
        return {
            "chat_id": chat_id,
            "session_id": session.session_id or "(none)",
            "idle_seconds": idle,
            "ttl_remaining": ttl_remaining,
        }

    def _load(self) -> None:
        """Load sessions from disk."""
        if not SESSIONS_FILE.exists():
            return
        try:
            with open(SESSIONS_FILE) as f:
                data = json.load(f)
            for item in data:
                s = Session(
                    chat_id=item["chat_id"],
                    session_id=item.get("session_id"),
                    last_active=item.get("last_active", 0),
                )
                self._sessions[s.chat_id] = s
        except (json.JSONDecodeError, KeyError) as e:
            log.warning("Failed to load sessions: %s", e)

    def _save(self) -> None:
        """Persist sessions to disk."""
        settings.SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        data = [
            {
                "chat_id": s.chat_id,
                "session_id": s.session_id,
                "last_active": s.last_active,
            }
            for s in self._sessions.values()
        ]
        with open(SESSIONS_FILE, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
