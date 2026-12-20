"""The unread window must be anchored at the last summarized message, not at
'newest N', or messages arriving mid-run are silently skipped forever."""

import asyncio
from types import SimpleNamespace

from catchup.__main__ import MAX_MESSAGES, _fetch
from conftest import fake


class StubClient:
    def __init__(self, unread):
        self.unread = unread
        self.get_messages_kwargs = None

    async def get_entity(self, group):
        return SimpleNamespace(id=99)

    def iter_dialogs(self):
        async def gen():
            yield SimpleNamespace(entity=SimpleNamespace(id=99), unread_count=self.unread)
        return gen()

    async def get_messages(self, entity, **kwargs):
        self.get_messages_kwargs = kwargs
        return [fake(7, "hi")]


def test_fetch_anchors_on_last_id_when_we_have_one():
    client = StubClient(unread=5)
    asyncio.run(_fetch(client, "@g", last_id=42))
    assert client.get_messages_kwargs["min_id"] == 42
    assert client.get_messages_kwargs["limit"] == MAX_MESSAGES


def test_fetch_falls_back_to_unread_count_on_first_run():
    client = StubClient(unread=5)
    asyncio.run(_fetch(client, "@g", last_id=0))
    assert client.get_messages_kwargs["limit"] == 5
    assert "min_id" not in client.get_messages_kwargs


def test_fetch_returns_nothing_when_no_unread_and_no_history_marker():
    client = StubClient(unread=0)
    assert asyncio.run(_fetch(client, "@g", last_id=0)) == []
    assert client.get_messages_kwargs is None
