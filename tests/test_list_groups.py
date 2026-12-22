"""A private group has no @username, so the only way to configure it is its
numeric id — which the user needs a way to see."""

import asyncio
from types import SimpleNamespace

from catchup.__main__ import _group_ref, _groups


def dialog(name, entity_id, unread, is_group=True, is_channel=False):
    return SimpleNamespace(
        name=name,
        id=entity_id,  # Telethon's marked id, the one get_entity understands
        entity=SimpleNamespace(id=abs(entity_id) % 10**10),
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


def test_numeric_group_is_passed_to_telethon_as_int():
    # As a string, Telethon would read the digits as a phone number.
    assert _group_ref("-1004358383502") == -1004358383502


def test_username_group_stays_a_string():
    assert _group_ref("@mygroup") == "@mygroup"
