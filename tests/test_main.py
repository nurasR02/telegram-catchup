"""On a fresh machine the state folder does not exist yet, and Telethon opens
its session file the moment the client is built."""

import asyncio
import sys

import pytest
import telethon

import catchup.__main__ as app


class StubClient:
    def __init__(self, session, api_id, api_hash):
        # What SQLite does for real: it cannot create a file in a missing folder.
        open(session + ".session", "w").close()
        self.loop = asyncio.new_event_loop()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.loop.close()
        return False

    async def iter_dialogs(self):
        return
        yield


def test_list_groups_works_on_a_fresh_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "STATE_DIR", tmp_path / "not" / "there" / "yet")
    monkeypatch.setattr(telethon, "TelegramClient", StubClient)
    monkeypatch.setattr(sys, "argv", ["catchup", "--list-groups"])
    monkeypatch.setenv("TG_API_ID", "1")
    monkeypatch.setenv("TG_API_HASH", "h")
    app.main()
