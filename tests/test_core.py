from catchup.core import format_messages, read_state, select_new, write_state
from conftest import fake


def test_select_new_keeps_only_newer_ids_oldest_first():
    msgs = [fake(3, "c"), fake(1, "a"), fake(2, "b")]
    assert [m.id for m in select_new(msgs, 1)] == [2, 3]


def test_select_new_returns_empty_when_nothing_newer():
    assert select_new([fake(1, "a"), fake(2, "b")], 2) == []


def test_format_messages_renders_sender_and_text():
    assert format_messages([fake(1, "hi", sender="Ada")]) == "Ada: hi"


def test_format_messages_labels_messages_without_text():
    out = format_messages([fake(1, None, sender="Ada"), fake(2, "hi", sender="Bo")])
    assert out.splitlines()[0] == "Ada: [non-text message]"
    assert out.splitlines()[1] == "Bo: hi"


def test_format_messages_handles_unknown_sender():
    assert format_messages([fake(1, "hi", sender=None)]).startswith("unknown: ")


def test_read_state_returns_zero_when_file_missing(tmp_path):
    assert read_state(tmp_path / "nope.json") == 0


def test_read_state_returns_zero_when_file_corrupt(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("not json")
    assert read_state(p) == 0


def test_write_then_read_state_roundtrips(tmp_path):
    p = tmp_path / "sub" / "state.json"
    write_state(p, 42)
    assert read_state(p) == 42
    assert p.stat().st_mode & 0o777 == 0o600
