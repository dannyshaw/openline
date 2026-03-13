"""Tests for openline.telegram — message splitting and authorization."""

from __future__ import annotations

from openline.telegram import MAX_MESSAGE_LENGTH, TelegramBot, _split_message
from openline.sessions import SessionManager
from unittest.mock import MagicMock, patch


class TestSplitMessage:
    def test_short_message_no_split(self) -> None:
        assert _split_message("hello") == ["hello"]

    def test_empty_string(self) -> None:
        assert _split_message("") == [""]

    def test_exact_limit(self) -> None:
        text = "a" * MAX_MESSAGE_LENGTH
        assert _split_message(text) == [text]

    def test_splits_on_newline(self) -> None:
        line = "x" * 2000
        text = f"{line}\n{line}\n{line}"
        chunks = _split_message(text)
        assert len(chunks) > 1
        for c in chunks:
            assert len(c) <= MAX_MESSAGE_LENGTH

    def test_splits_on_space(self) -> None:
        word = "x" * 100
        text = " ".join([word] * 50)  # 5000+ chars, no newlines
        chunks = _split_message(text)
        assert len(chunks) > 1
        for c in chunks:
            assert len(c) <= MAX_MESSAGE_LENGTH

    def test_hard_split_no_whitespace(self) -> None:
        text = "x" * (MAX_MESSAGE_LENGTH + 100)
        chunks = _split_message(text)
        assert len(chunks) == 2
        assert chunks[0] == "x" * MAX_MESSAGE_LENGTH
        assert chunks[1] == "x" * 100

    def test_preserves_all_content(self) -> None:
        line = "hello world " * 500
        chunks = _split_message(line)
        joined = "".join(chunks)
        # Content preserved (modulo stripped whitespace at split points)
        assert len(joined) >= len(line.strip()) - 10  # rough check


class TestTelegramBotAuth:
    @patch("openline.sessions.SESSIONS_FILE")
    @patch("openline.settings.SETTINGS_DIR")
    @patch("openline.settings.SETTINGS_FILE")
    def test_allow_all_when_no_whitelist(self, *_mocks) -> None:
        sm = MagicMock(spec=SessionManager)
        bot = TelegramBot(token="t", session_manager=sm)
        assert bot._is_allowed(12345) is True
        assert bot._is_allowed(None) is True

    @patch("openline.sessions.SESSIONS_FILE")
    @patch("openline.settings.SETTINGS_DIR")
    @patch("openline.settings.SETTINGS_FILE")
    def test_whitelist_blocks_unauthorized(self, *_mocks) -> None:
        sm = MagicMock(spec=SessionManager)
        bot = TelegramBot(token="t", allowed_users={100, 200}, session_manager=sm)
        assert bot._is_allowed(100) is True
        assert bot._is_allowed(300) is False
        assert bot._is_allowed(None) is False
