"""Typer CLI: chat, install, uninstall, status, config, send."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

from openline import settings
from openline.scheduler import LOG_DIR, LaunchdDaemon
from openline.sessions import SessionManager

app = typer.Typer(help="Openline — Claude session runner (Telegram chat + one-shot prompts).")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
# httpx logs each request URL at INFO, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _get(ctx: typer.Context, name: str, cli_value):
    """Return CLI value if explicitly passed, else fall back to settings."""
    src = ctx.get_parameter_source(name)
    explicitly_set = src is not None and src.name != "DEFAULT"
    if explicitly_set:
        return cli_value
    return settings.load().get(name, cli_value)


@app.command()
def chat(
    ctx: typer.Context,
    model: str = typer.Option("sonnet", help="Claude model."),
    budget: float = typer.Option(2.00, help="Max USD per query."),
    dir: Path = typer.Option(Path("."), help="Brain repo directory."),
    chat_prompt: Path = typer.Option(Path("config/CHAT.md"), help="System prompt file (relative to dir)."),
    session_ttl: int = typer.Option(3600, help="Session TTL in seconds."),
) -> None:
    """Start the Telegram chat bot (long polling, foreground)."""
    model = _get(ctx, "model", model)
    budget = float(_get(ctx, "budget", budget))
    dir = Path(_get(ctx, "dir", dir))
    chat_prompt = Path(_get(ctx, "chat_prompt", chat_prompt))
    session_ttl = int(_get(ctx, "session_ttl", session_ttl))

    project_dir = dir.resolve()
    prompt_path = chat_prompt if chat_prompt.is_absolute() else project_dir / chat_prompt

    s = settings.load()
    token = s.get("telegram_token", "")
    if not token:
        typer.echo("Error: telegram_token not set. Run: openline config telegram_token YOUR_TOKEN", err=True)
        raise SystemExit(1)

    allowed_users_str = s.get("allowed_users", "")
    allowed_users: set[int] | None = None
    if allowed_users_str:
        allowed_users = {int(uid.strip()) for uid in str(allowed_users_str).split(",") if uid.strip()}

    system_prompt = ""
    if prompt_path.exists():
        system_prompt = prompt_path.read_text()
        typer.echo(f"Loaded prompt: {prompt_path}")
    else:
        typer.echo(f"Warning: prompt file not found: {prompt_path}", err=True)

    from openline.telegram import TelegramBot

    session_manager = SessionManager(ttl=session_ttl)
    bot = TelegramBot(
        token=token,
        allowed_users=allowed_users,
        session_manager=session_manager,
        system_prompt=system_prompt,
        project_dir=str(project_dir),
        model=model,
        budget=budget,
    )

    tg_app = bot.build_app()
    typer.echo(f"Polling... (model={model}, budget=${budget:.2f}, dir={project_dir})")
    tg_app.run_polling(drop_pending_updates=True)


@app.command()
def install(
    ctx: typer.Context,
    model: str = typer.Option("sonnet", help="Claude model."),
    budget: float = typer.Option(2.00, help="Max USD per query."),
    dir: Path = typer.Option(Path("."), help="Brain repo directory."),
    chat_prompt: Path = typer.Option(Path("config/CHAT.md"), help="System prompt file."),
    session_ttl: int = typer.Option(3600, help="Session TTL in seconds."),
) -> None:
    """Install as a launchd KeepAlive daemon."""
    model = _get(ctx, "model", model)
    budget = float(_get(ctx, "budget", budget))
    dir = Path(_get(ctx, "dir", dir))
    chat_prompt = Path(_get(ctx, "chat_prompt", chat_prompt))
    session_ttl = int(_get(ctx, "session_ttl", session_ttl))

    project_dir = dir.resolve()
    prompt_resolved = chat_prompt if chat_prompt.is_absolute() else project_dir / chat_prompt

    if not prompt_resolved.exists():
        typer.echo(f"Warning: prompt file not found: {prompt_resolved}", err=True)

    s = settings.load()
    if not s.get("telegram_token"):
        typer.echo("Error: telegram_token not set. Run: openline config telegram_token YOUR_TOKEN", err=True)
        raise SystemExit(1)

    # Save resolved settings
    settings.save({
        "model": model,
        "budget": budget,
        "dir": str(project_dir),
        "chat_prompt": str(prompt_resolved),
        "session_ttl": session_ttl,
        "telegram_token": s.get("telegram_token", ""),
        "telegram_chat_id": s.get("telegram_chat_id", ""),
        "allowed_users": s.get("allowed_users", ""),
    })

    openline_bin = _find_binary()
    daemon = LaunchdDaemon()
    summary = daemon.install(openline_bin)
    typer.echo(summary)
    typer.echo(f"\n  Project:  {project_dir}")
    typer.echo(f"  Model:    {model}")
    typer.echo(f"  Budget:   ${budget}/query")
    typer.echo(f"  Settings: {settings.SETTINGS_FILE}")


@app.command()
def uninstall() -> None:
    """Remove the launchd daemon."""
    daemon = LaunchdDaemon()
    msg = daemon.uninstall()
    typer.echo(msg)


@app.command()
def status() -> None:
    """Show settings and daemon status."""
    s = settings.load()
    typer.echo(f"Settings: {settings.SETTINGS_FILE}")
    if settings.SETTINGS_FILE.exists():
        for k, v in s.items():
            # Mask the token
            display_v = v
            if k == "telegram_token" and v:
                display_v = v[:8] + "..." if len(str(v)) > 8 else "***"
            default = settings.DEFAULTS.get(k)
            marker = "" if v != default else " (default)"
            typer.echo(f"  {k}: {display_v}{marker}")
    else:
        typer.echo("  (no settings file — using defaults)")

    typer.echo("")
    daemon = LaunchdDaemon()
    for line in daemon.status_lines():
        typer.echo(line)

    typer.echo(f"\nLog dir: {LOG_DIR}")
    if LOG_DIR.exists():
        log_files = sorted(LOG_DIR.glob("*.log"), reverse=True)
        if log_files:
            latest = log_files[0]
            typer.echo(f"Latest log: {latest}")
            content = latest.read_text()
            lines = content.strip().splitlines()
            if lines:
                typer.echo("Last lines:")
                for line in lines[-5:]:
                    typer.echo(f"  {line}")
    else:
        typer.echo("No logs yet.")


@app.command("config")
def config_cmd(
    key: Optional[str] = typer.Argument(None, help="Setting key to get/set."),
    value: Optional[str] = typer.Argument(None, help="Value to set."),
) -> None:
    """View or update settings. Run bare to see all, with key to get, with key+value to set."""
    s = settings.load()

    if key is None:
        typer.echo(f"{settings.SETTINGS_FILE}")
        for k, v in s.items():
            display_v = v
            if k == "telegram_token" and v:
                display_v = str(v)[:8] + "..." if len(str(v)) > 8 else "***"
            typer.echo(f"  {k}: {display_v}")
        return

    if value is None:
        if key in s:
            typer.echo(s[key])
        else:
            typer.echo(f"Unknown key: {key}", err=True)
            typer.echo(f"Valid keys: {', '.join(settings.DEFAULTS.keys())}", err=True)
            raise SystemExit(1)
        return

    if key not in settings.DEFAULTS:
        typer.echo(f"Unknown key: {key}", err=True)
        typer.echo(f"Valid keys: {', '.join(settings.DEFAULTS.keys())}", err=True)
        raise SystemExit(1)

    default = settings.DEFAULTS[key]
    if isinstance(default, int):
        s[key] = int(value)
    elif isinstance(default, float):
        s[key] = float(value)
    else:
        s[key] = value

    settings.save(s)
    typer.echo(f"{key} = {s[key]}")


@app.command()
def send(
    message: str = typer.Argument(..., help="Message to send via Telegram."),
) -> None:
    """Send a message to the configured Telegram chat (direct HTTP, no daemon needed)."""
    s = settings.load()
    token = s.get("telegram_token", "")
    chat_id = s.get("telegram_chat_id", "")

    if not token:
        typer.echo("Error: telegram_token not set.", err=True)
        raise SystemExit(1)
    if not chat_id:
        typer.echo("Error: telegram_chat_id not set.", err=True)
        raise SystemExit(1)

    from openline.telegram import send_direct

    asyncio.run(send_direct(token, chat_id, message))
    typer.echo("Sent.")


def _find_binary() -> str:
    result = subprocess.run(["which", "openline"], capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip()
    return f"{sys.executable} -m openline.cli"


if __name__ == "__main__":
    app()
