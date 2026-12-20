"""Pure logic: which messages are new, how they read, and what we already did."""

import json
import os
from pathlib import Path


def select_new(messages, last_id):
    """Messages newer than the last one we already summarized, oldest first."""
    return sorted((m for m in messages if m.id > last_id), key=lambda m: m.id)


def _sender_name(message):
    sender = getattr(message, "sender", None)
    if sender is None:
        return "unknown"
    name = getattr(sender, "first_name", None) or getattr(sender, "title", None)
    return name or "unknown"


def format_messages(messages):
    """One `sender: text` line per message, for the LLM to read."""
    return "\n".join(
        f"{_sender_name(m)}: {m.text or '[non-text message]'}" for m in messages
    )


def read_state(path):
    """Id of the newest message already summarized; 0 if we have no usable record."""
    try:
        return int(json.loads(Path(path).read_text())["last_id"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def write_state(path, last_id):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"last_id": last_id}))
    os.chmod(path, 0o600)  # holds nothing secret, but lives beside the session file
