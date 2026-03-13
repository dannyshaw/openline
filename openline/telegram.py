"""Telegram bot — handlers, long polling, typing indicator."""

from __future__ import annotations

import logging

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from openline import agent
from openline.sessions import SessionManager

log = logging.getLogger(__name__)

# Telegram message limit
MAX_MESSAGE_LENGTH = 4096


def _split_message(text: str) -> list[str]:
    """Split text into chunks that fit Telegram's message limit."""
    if len(text) <= MAX_MESSAGE_LENGTH:
        return [text]
    chunks = []
    while text:
        if len(text) <= MAX_MESSAGE_LENGTH:
            chunks.append(text)
            break
        # Find a good split point (newline or space)
        split_at = text.rfind("\n", 0, MAX_MESSAGE_LENGTH)
        if split_at == -1:
            split_at = text.rfind(" ", 0, MAX_MESSAGE_LENGTH)
        if split_at == -1:
            split_at = MAX_MESSAGE_LENGTH
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip()
    return chunks


class TelegramBot:
    """Telegram bot that routes messages through the Claude Agent SDK."""

    def __init__(
        self,
        token: str,
        *,
        allowed_users: set[int] | None = None,
        session_manager: SessionManager,
        system_prompt: str = "",
        project_dir: str = ".",
        model: str = "sonnet",
        budget: float = 2.00,
    ) -> None:
        self.token = token
        self.allowed_users = allowed_users
        self.sessions = session_manager
        self.system_prompt = system_prompt
        self.project_dir = project_dir
        self.model = model
        self.budget = budget

    def _is_allowed(self, user_id: int | None) -> bool:
        """Check if user is in the allowed list (empty = allow all)."""
        if not self.allowed_users:
            return True
        return user_id is not None and user_id in self.allowed_users

    async def _handle_message(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle incoming text messages."""
        if not update.message or not update.message.text:
            return
        user_id = update.effective_user.id if update.effective_user else None
        chat_id = update.effective_chat.id  # type: ignore[union-attr]
        username = update.effective_user.username if update.effective_user else None
        log.info("Message from user_id=%s chat_id=%s @%s", user_id, chat_id, username)

        if not self._is_allowed(user_id):
            log.warning("Unauthorized — user %s not in allowed_users", user_id)
            return

        text = update.message.text

        # Acquire per-chat lock (one query at a time)
        lock = self.sessions.lock(chat_id)
        if lock.locked():
            await update.message.reply_text("Still thinking on the last one...")
            return

        async with lock:
            # Send typing indicator
            await context.bot.send_chat_action(
                chat_id=chat_id, action=ChatAction.TYPING
            )

            session = self.sessions.get(chat_id)
            try:
                response_text, new_session_id = await agent.send_message(
                    text,
                    session_id=session.session_id,
                    system_prompt=self.system_prompt,
                    project_dir=self.project_dir,
                    model=self.model,
                    budget=self.budget,
                )

                self.sessions.update(chat_id, new_session_id)

                if not response_text:
                    response_text = "(No response)"

                for chunk in _split_message(response_text):
                    await update.message.reply_text(chunk)

            except Exception as e:
                log.exception("Agent error for chat %s: %s", chat_id, e)
                # If resume failed, try fresh session
                if session.session_id:
                    log.info("Retrying with fresh session for chat %s", chat_id)
                    self.sessions.reset(chat_id)
                    try:
                        response_text, new_session_id = await agent.send_message(
                            text,
                            session_id=None,
                            system_prompt=self.system_prompt,
                            project_dir=self.project_dir,
                            model=self.model,
                            budget=self.budget,
                        )
                        self.sessions.update(chat_id, new_session_id)
                        for chunk in _split_message(response_text or "(No response)"):
                            await update.message.reply_text(chunk)
                    except Exception as e2:
                        log.exception("Retry also failed: %s", e2)
                        await update.message.reply_text(
                            f"Something went wrong: {e2}"
                        )
                else:
                    await update.message.reply_text(f"Something went wrong: {e}")

    async def _handle_new(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /new command — reset session."""
        if not update.message:
            return
        user_id = update.effective_user.id if update.effective_user else None
        if not self._is_allowed(user_id):
            return

        chat_id = update.effective_chat.id  # type: ignore[union-attr]
        self.sessions.reset(chat_id)
        await update.message.reply_text("Fresh session started.")

    async def _handle_status(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /status command — show session info."""
        if not update.message:
            return
        user_id = update.effective_user.id if update.effective_user else None
        if not self._is_allowed(user_id):
            return

        chat_id = update.effective_chat.id  # type: ignore[union-attr]
        info = self.sessions.info(chat_id)
        lines = [
            f"Session: {info['session_id']}",
            f"Idle: {info['idle_seconds']}s",
            f"TTL remaining: {info['ttl_remaining']}s",
            f"Model: {self.model}",
            f"Budget: ${self.budget:.2f}",
        ]
        await update.message.reply_text("\n".join(lines))

    def build_app(self) -> Application:
        """Build and return the Telegram Application (does not start polling)."""
        app = Application.builder().token(self.token).build()
        app.add_handler(CommandHandler("new", self._handle_new))
        app.add_handler(CommandHandler("status", self._handle_status))
        app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message)
        )
        return app


async def send_direct(token: str, chat_id: str | int, text: str) -> None:
    """Send a message directly via HTTP (no bot daemon needed).

    Used by heartbeat for nudges/alerts: `openline send "message"`.
    """
    import telegram

    bot = telegram.Bot(token=token)
    for chunk in _split_message(text):
        await bot.send_message(chat_id=int(chat_id), text=chunk)
