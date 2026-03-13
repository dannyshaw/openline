"""Claude Agent SDK wrapper — query, resume, stream."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import AsyncIterator

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
    query,
)

log = logging.getLogger(__name__)


async def send_message(
    text: str,
    *,
    session_id: str | None = None,
    system_prompt: str = "",
    project_dir: str | Path = ".",
    model: str = "sonnet",
    budget: float = 2.00,
) -> tuple[str, str | None]:
    """Send a prompt via the Agent SDK and return (response_text, new_session_id).

    Used by both chat (per Telegram message) and run (one-shot) modes.
    """
    options = ClaudeAgentOptions(
        cwd=str(project_dir),
        permission_mode="bypassPermissions",
        system_prompt=system_prompt,
        setting_sources=["project"],  # loads CLAUDE.md + .mcp.json from cwd
        model=model,
        max_budget_usd=budget,
    )
    if session_id:
        options.resume = session_id  # type: ignore[attr-defined]

    response_text = ""
    new_session_id: str | None = None

    async for message in query(prompt=text, options=options):
        if isinstance(message, SystemMessage) and message.subtype == "init":
            new_session_id = message.data.get("session_id")
        elif isinstance(message, ResultMessage):
            response_text = message.result
            # session_id may also be on the result in some SDK versions
            if not new_session_id and hasattr(message, "session_id"):
                new_session_id = getattr(message, "session_id", None)

    return response_text, new_session_id


async def stream_message(
    text: str,
    *,
    session_id: str | None = None,
    system_prompt: str = "",
    project_dir: str | Path = ".",
    model: str = "sonnet",
    budget: float = 2.00,
) -> AsyncIterator[tuple[str, str | None]]:
    """Stream responses — yields (chunk, session_id) as they arrive.

    The final yield has the complete response text. session_id is set once
    the init message is received, then carried through.
    """
    options = ClaudeAgentOptions(
        cwd=str(project_dir),
        permission_mode="bypassPermissions",
        system_prompt=system_prompt,
        setting_sources=["project"],
        model=model,
        max_budget_usd=budget,
    )
    if session_id:
        options.resume = session_id  # type: ignore[attr-defined]

    new_session_id: str | None = None

    async for message in query(prompt=text, options=options):
        if isinstance(message, SystemMessage) and message.subtype == "init":
            new_session_id = message.data.get("session_id")
        elif isinstance(message, ResultMessage):
            if not new_session_id and hasattr(message, "session_id"):
                new_session_id = getattr(message, "session_id", None)
            yield message.result, new_session_id
