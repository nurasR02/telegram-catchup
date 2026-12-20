import pytest

from catchup.__main__ import run
from catchup.core import read_state, write_state
from conftest import fake


def boom(*args, **kwargs):
    raise AssertionError("should not have been called")


def raises(*args, **kwargs):
    raise RuntimeError("upstream failed")


def test_run_sends_nothing_when_no_messages(tmp_path):
    sent = []
    assert run(lambda: [], boom, sent.append, tmp_path / "s.json") == "nothing-new"
    assert sent == []


def test_run_sends_nothing_when_all_messages_already_summarized(tmp_path):
    p = tmp_path / "s.json"
    write_state(p, 5)
    sent = []
    assert run(lambda: [fake(4, "old"), fake(5, "old")], boom, sent.append, p) == "nothing-new"
    assert sent == []


def test_run_sends_summary_and_advances_state(tmp_path):
    p = tmp_path / "s.json"
    sent = []
    assert run(lambda: [fake(1, "hi")], lambda t: "SUM", sent.append, p) == "sent"
    assert sent == ["SUM"]
    assert read_state(p) == 1


def test_run_leaves_state_unchanged_when_summarize_raises(tmp_path):
    p = tmp_path / "s.json"
    write_state(p, 3)
    with pytest.raises(RuntimeError):
        run(lambda: [fake(9, "hi")], raises, boom, p)
    assert read_state(p) == 3


def test_run_leaves_state_unchanged_when_send_raises(tmp_path):
    p = tmp_path / "s.json"
    write_state(p, 3)
    with pytest.raises(RuntimeError):
        run(lambda: [fake(9, "hi")], lambda t: "SUM", raises, p)
    assert read_state(p) == 3


def test_run_does_not_advance_state_when_advance_is_off(tmp_path):
    p = tmp_path / "s.json"
    sent = []
    assert run(lambda: [fake(1, "hi")], lambda t: "SUM", sent.append, p, advance_state=False) == "sent"
    assert sent == ["SUM"]
    assert read_state(p) == 0


def test_run_sends_nothing_and_holds_state_when_summary_is_empty(tmp_path):
    p = tmp_path / "s.json"
    sent = []
    assert run(lambda: [fake(1, "hi")], lambda t: "   ", sent.append, p) == "nothing-new"
    assert sent == []
    assert read_state(p) == 0
