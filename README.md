# openline

Claude session runner — Telegram chat bot and one-shot prompt executor powered by the [Claude Agent SDK](https://docs.anthropic.com/en/docs/agents/claude-agent-sdk).

Openline lets you talk to Claude via Telegram with persistent sessions, configurable budgets, and automatic session expiry. It can run as a foreground process or a macOS launchd daemon that auto-restarts on crash.

## Install

```bash
pip install .
```

## Quick start

```bash
# Set your Telegram bot token (from @BotFather)
openline config telegram_token YOUR_TOKEN

# Start the bot
openline chat
```

The bot will long-poll Telegram for messages and route them through the Claude Agent SDK.

## Configuration

All settings are stored in `~/.openline/settings.json`. View or change them with:

```bash
openline config                    # list all
openline config model              # get one
openline config model opus         # set one
```

| Key | Default | Description |
|-----|---------|-------------|
| `telegram_token` | *(required)* | Telegram bot token |
| `telegram_chat_id` | | Chat ID for `openline send` |
| `allowed_users` | *(empty = allow all)* | Comma-separated Telegram user IDs |
| `model` | `sonnet` | Claude model name |
| `budget` | `2.00` | Max USD per query |
| `dir` | `.` | Project directory (loads CLAUDE.md + .mcp.json) |
| `chat_prompt` | `config/CHAT.md` | System prompt file (relative to dir) |
| `session_ttl` | `3600` | Session expiry in seconds |

## Commands

```bash
openline chat                      # start bot (foreground)
openline install                   # install as macOS launchd daemon
openline uninstall                 # remove daemon
openline status                    # show settings + daemon state
openline config [key] [value]      # view/update settings
openline send "message"            # send a message directly (no daemon needed)
```

### Telegram bot commands

- `/new` — start a fresh Claude session
- `/status` — show current session info

## System prompt

Create a `config/CHAT.md` in your project directory (or wherever `chat_prompt` points). See `CHAT.md.example` for a starting point.

## Running as a daemon

```bash
openline install
```

This creates a macOS launchd KeepAlive agent that auto-restarts the bot on crash. Logs go to `~/.openline/logs/chat.log`.

## Tests

```bash
pip install ".[dev]"
pytest
```

## License

MIT
