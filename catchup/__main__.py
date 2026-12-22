"""Entry point: read what you missed in one Telegram group, summarize, deliver."""

import os
import sys
from pathlib import Path

from catchup.core import format_messages, read_state, select_new, write_state
from catchup.io_out import send_telegram, summarize

STATE_DIR = Path.home() / ".local" / "state" / "telegram-catchup"
# shortcut: caps one summary at 200 messages, revisit if the group regularly
# outruns the cron interval
MAX_MESSAGES = 200
DEFAULT_BASE_URL = {
    "anthropic": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
}
DEFAULT_MODEL = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4o-mini"}


def run(fetch, summarize_fn, send_fn, state_path, advance_state=True):
    """Summarize anything newer than the last run and deliver it, exactly once.

    State advances only after send_fn returns: a failed summary or send must
    leave those messages to be picked up again, not silently dropped.
    """
    new = select_new(fetch(), read_state(state_path))
    if not new:
        return "nothing-new"
    summary = summarize_fn(format_messages(new))
    if not summary.strip():
        # An empty summary would be rejected by Telegram; hold the marker and
        # let the next run try these messages again.
        return "nothing-new"
    send_fn(summary)
    if advance_state:
        write_state(state_path, new[-1].id)
    return "sent"


def _env(name, default=None):
    value = os.environ.get(name, default)
    if not value:  # an empty value is as broken as a missing one, and harder to spot
        sys.exit(f"missing environment variable: {name}")
    return value


def _group_ref(value):
    """A numeric id must reach Telethon as an int; anything else is a username."""
    return int(value) if value.lstrip("-").isdigit() else value


async def _groups(client):
    """Every group and channel you are in, with its numeric id.

    A private group has no @username, so its id is the only way to name it.
    """
    found = []
    async for dialog in client.iter_dialogs():
        if dialog.is_group or dialog.is_channel:
            found.append((dialog.name, dialog.id, dialog.unread_count))
    return found


async def _fetch(client, group, last_id):
    """Messages we have not summarized yet, newest first. Never marks the chat read.

    Anchored on last_id rather than sized by unread_count: a window of "the
    newest unread_count messages" would drop a genuinely unread message for
    every message that arrives between the two API calls, and the state would
    then advance past it, so no later run could recover it.
    """
    entity = await client.get_entity(group)
    if last_id:
        return await client.get_messages(entity, limit=MAX_MESSAGES, min_id=last_id)
    unread = 0
    async for dialog in client.iter_dialogs():
        if dialog.entity.id == entity.id:
            unread = dialog.unread_count
            break
    if unread == 0:
        return []
    return await client.get_messages(entity, limit=min(unread, MAX_MESSAGES))


def main():
    from telethon import TelegramClient

    dry_run = "--dry-run" in sys.argv[1:]
    # Before any TelegramClient: it opens its session file on construction.
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    if "--list-groups" in sys.argv[1:]:
        client = TelegramClient(
            str(STATE_DIR / "catchup"), int(_env("TG_API_ID")), _env("TG_API_HASH")
        )
        with client:
            for name, entity_id, unread in client.loop.run_until_complete(
                _groups(client)
            ):
                print(f"{entity_id}\t{unread} unread\t{name}")
        return

    style = os.environ.get("LLM_STYLE", "anthropic")
    if style not in DEFAULT_BASE_URL:
        sys.exit(f"LLM_STYLE must be 'anthropic' or 'openai', not {style!r}")
    api_key = _env("LLM_API_KEY")
    base_url = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL[style]).rstrip("/")
    model = os.environ.get("LLM_MODEL", DEFAULT_MODEL[style])
    group = _group_ref(_env("TG_GROUP"))
    bot_token = _env("TG_BOT_TOKEN") if not dry_run else os.environ.get("TG_BOT_TOKEN", "")
    chat_id = _env("TG_MY_CHAT_ID") if not dry_run else os.environ.get("TG_MY_CHAT_ID", "")

    client = TelegramClient(
        str(STATE_DIR / "catchup"), int(_env("TG_API_ID")), _env("TG_API_HASH")
    )

    state_path = STATE_DIR / "state.json"
    with client:
        messages = client.loop.run_until_complete(
            _fetch(client, group, read_state(state_path))
        )
        outcome = run(
            lambda: messages,
            lambda transcript: summarize(
                transcript, api_key=api_key, base_url=base_url, model=model, style=style
            ),
            print if dry_run else (
                lambda text: send_telegram(text, bot_token=bot_token, chat_id=chat_id)
            ),
            state_path,
            advance_state=not dry_run,
        )
    if outcome == "nothing-new":
        print("nothing new")


if __name__ == "__main__":
    main()
