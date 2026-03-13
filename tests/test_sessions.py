"""Tests for openline.sessions."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch

from openline import settings
from openline.sessions import Session, SessionManager


def _patch_paths(tmp_path: Path):
    settings_dir = tmp_path / ".openline"
    settings_file = settings_dir / "settings.json"
    sessions_file = settings_dir / "sessions.json"
    return patch.multiple(
        "openline.sessions",
        SESSIONS_FILE=sessions_file,
    ), patch.multiple(
        settings,
        SETTINGS_DIR=settings_dir,
        SETTINGS_FILE=settings_file,
    )


class TestSession:
    def test_defaults(self) -> None:
        s = Session(chat_id=123)
        assert s.chat_id == 123
        assert s.session_id is None
        assert isinstance(s.last_active, float)


class TestSessionManager:
    def test_get_creates_new_session(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            s = sm.get(42)
        assert s.chat_id == 42
        assert s.session_id is None

    def test_get_returns_same_session(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            s1 = sm.get(42)
            s2 = sm.get(42)
        assert s1 is s2

    def test_ttl_expiry(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=10)
            sm.update(1, "sess-abc")
            # Manually set last_active to the past
            sm._sessions[1].last_active = time.time() - 20
            s = sm.get(1)
        assert s.session_id is None  # expired

    def test_ttl_not_expired(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            sm.update(1, "sess-abc")
            s = sm.get(1)
        assert s.session_id == "sess-abc"

    def test_update_persists(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            d = tmp_path / ".openline"
            d.mkdir(parents=True)
            sm = SessionManager(ttl=3600)
            sm.update(1, "sess-xyz")
            data = json.loads((d / "sessions.json").read_text())
        assert len(data) == 1
        assert data[0]["session_id"] == "sess-xyz"

    def test_reset_clears_session_id(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            sm.update(1, "sess-abc")
            sm.reset(1)
        assert sm._sessions[1].session_id is None

    def test_reset_nonexistent_is_noop(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            sm.reset(999)  # should not raise

    def test_lock_returns_async_lock(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            lock = sm.lock(1)
        assert isinstance(lock, asyncio.Lock)
        assert sm.lock(1) is lock  # same lock

    def test_info_no_session(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            info = sm.info(42)
        assert info["session_id"] == "(none)"
        assert info["idle_seconds"] == 0
        assert info["ttl_remaining"] == 0

    def test_info_active_session(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            sm = SessionManager(ttl=3600)
            sm.update(1, "sess-abc")
            info = sm.info(1)
        assert info["session_id"] == "sess-abc"
        assert info["ttl_remaining"] > 0

    def test_load_from_disk(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            d = tmp_path / ".openline"
            d.mkdir(parents=True)
            data = [{"chat_id": 1, "session_id": "restored", "last_active": time.time()}]
            (d / "sessions.json").write_text(json.dumps(data))
            sm = SessionManager(ttl=3600)
        assert sm._sessions[1].session_id == "restored"

    def test_load_handles_corrupt_file(self, tmp_path: Path) -> None:
        p1, p2 = _patch_paths(tmp_path)
        with p1, p2:
            d = tmp_path / ".openline"
            d.mkdir(parents=True)
            (d / "sessions.json").write_text("not json")
            sm = SessionManager(ttl=3600)  # should not raise
        assert sm._sessions == {}
