"""A private group has no @username, so the only way to configure it is its
numeric id — which the user needs a way to see."""

import asyncio
from types import SimpleNamespace

from catchup.__main__ import _groups


def dialog(name, entity_id, unread, is_group=True, is_channel=False):
    return SimpleNamespace(
        name=name,
        entity=SimpleNamespace(id=entity_id),
        unread_count=unread,
        is_group=is_group,
        is_channel=is_channel,
    )


class StubClient:
    def __init__(self, dialogs):
        self._dialogs = dialogs

    def iter_dialogs(self):
        async def gen():
            for d in self._dialogs:
                yield d
        return gen()


def test_groups_lists_name_id_and_unread():
    client = StubClient([dialog("Study Group", -1001234, 7)])
    assert asyncio.run(_groups(client)) == [("Study Group", -1001234, 7)]


def test_groups_skips_one_to_one_chats():
    client = StubClient([
        dialog("Mum", 555, 2, is_group=False, is_channel=False),
        dialog("Study Group", -1001234, 7),
        dialog("Some Channel", -1009999, 1, is_group=False, is_channel=True),
    ])
    assert [name for name, _, _ in asyncio.run(_groups(client))] == ["Study Group", "Some Channel"]
