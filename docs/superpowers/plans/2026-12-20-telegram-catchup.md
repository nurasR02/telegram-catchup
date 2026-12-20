# Telegram Catch-up Summarizer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A cron-run script that reads the user's genuinely unread messages in one Telegram group, summarizes them with an LLM, and pushes the summary to the user's own Telegram bot chat.

**Architecture:** One package, three files: pure logic (`core.py`), outbound IO (`io_out.py`), and the Telethon-driven entry point (`catchup.py`). Pure logic is unit-tested; the two IO seams are tested by stubbing `urllib.request.urlopen`; the Telethon read path is exercised only by a manual run, since it needs a real logged-in account.

**Tech Stack:** Python 3.11+, Telethon (only third-party dependency), stdlib `urllib` for both the LLM call and the Telegram Bot API call, `pytest`.

**Spec:** `docs/DESIGN.md`

## Global Constraints

- Never call Telethon's `read_history` or otherwise mark the group read.
- No database, no server, no daemon, no web UI. One cron-invocable script.
- All configuration via environment variables: `TG_API_ID`, `TG_API_HASH`, `TG_GROUP`, `TG_BOT_TOKEN`, `TG_MY_CHAT_ID`, `LLM_API_KEY`, `LLM_BASE_URL` (optional), `LLM_MODEL` (optional), `LLM_STYLE` (optional, `anthropic` default or `openai`).
- Only third-party dependency permitted: `telethon`. Everything else is stdlib.
- Session file and state file default under `~/.local/state/telegram-catchup/` and are created with mode `0o600`.
- Send nothing when there is nothing new. Never summarize the same message twice.

## Review Focus

1. **LLM or Telegram send fails** — the state file must not advance, or those messages are lost forever; the next run must retry them. (Test in Task 3.)
2. **Non-text messages** (photos, stickers, polls, service messages) — `message.text` is `None`; formatting must skip or label them rather than crash. (Test in Task 1.)
3. **Summary longer than Telegram's 4096-character limit** — `sendMessage` rejects it; the summary must be split or truncated so delivery still happens. (Test in Task 2.)
4. **Message text containing Markdown or HTML** — with a `parse_mode` set, Telegram rejects the whole message; send plain text with no `parse_mode`. (Test in Task 2.)
5. **Second run with nothing new** (`unread_count` still positive because the user has not opened the chat) — must send nothing, not re-summarize. (Test in Task 1.)

---

### Task 1: Pure core — selection, formatting, state

**Files:**
- Create: `catchup/core.py`
- Create: `tests/test_core.py`
- Create: `pyproject.toml` (name, Python floor, `telethon` dependency, pytest config)
- Create: `.gitignore` (ignore `*.session`, `state.json`, `.venv`, `__pycache__`)

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `select_new(messages: list, last_id: int) -> list` — returns messages with `id > last_id`, oldest first.
  - `format_messages(messages: list) -> str` — one `"<sender>: <text>"` line per message.
  - `read_state(path: Path) -> int` — last summarized message id, `0` when the file is absent or unparsable.
  - `write_state(path: Path, last_id: int) -> None` — writes the file with mode `0o600`, creating parent directories.

Tests use a small local stand-in for a Telethon message (an object or namespace with `id`, `text`, and a `sender` carrying a display name) — not real Telethon objects.

- [ ] **Step 1: `git init` and write the failing tests**

```python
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
    p = tmp_path / "state.json"; p.write_text("not json")
    assert read_state(p) == 0

def test_write_then_read_state_roundtrips(tmp_path):
    p = tmp_path / "sub" / "state.json"
    write_state(p, 42)
    assert read_state(p) == 42
    assert p.stat().st_mode & 0o777 == 0o600
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_core.py -v`
Expected: FAIL — `catchup.core` does not exist.

- [ ] **Step 3: Implement the four functions in `catchup/core.py`**

`select_new` sorts by `id`. `format_messages` reads the sender's display name from the Telethon sender object, falling back to `"unknown"`, and substitutes `"[non-text message]"` when `text` is falsy. `read_state` swallows `OSError` and `ValueError` and returns `0`. `write_state` uses JSON and `os.chmod` after writing.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_core.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml .gitignore catchup/core.py tests/test_core.py
git commit -m "add message selection, formatting and state persistence"
```

---

### Task 2: Outbound IO — LLM summary and bot delivery

**Files:**
- Create: `catchup/io_out.py`
- Create: `tests/test_io_out.py`

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces:
  - `summarize(transcript: str, *, api_key: str, base_url: str, model: str, style: str) -> str` — one HTTP POST via `urllib.request`; `style == "anthropic"` posts to `{base_url}/messages` with an `x-api-key` header and reads `content[0].text`; `style == "openai"` posts to `{base_url}/chat/completions` with a bearer token and reads `choices[0].message.content`. Raises on a non-2xx response.
  - `send_telegram(text: str, *, bot_token: str, chat_id: str) -> None` — POSTs each chunk of `split_for_telegram(text)` to `https://api.telegram.org/bot{bot_token}/sendMessage` with no `parse_mode`. Raises on a non-2xx response.
  - `split_for_telegram(text: str, limit: int = 4096) -> list[str]` — splits on newlines where possible, hard-splits a single over-long line.

Tests monkeypatch `urllib.request.urlopen` with a stub that records the request and returns canned JSON; no network.

- [ ] **Step 1: Write the failing tests**

```python
def test_split_for_telegram_returns_single_chunk_when_short():
    assert split_for_telegram("hello") == ["hello"]

def test_split_for_telegram_never_exceeds_limit():
    text = "\n".join(f"line {i}" for i in range(2000))
    chunks = split_for_telegram(text)
    assert len(chunks) > 1
    assert all(len(c) <= 4096 for c in chunks)
    assert "".join(c.replace("\n", "") for c in chunks) == text.replace("\n", "")

def test_split_for_telegram_hard_splits_one_long_line():
    assert all(len(c) <= 10 for c in split_for_telegram("x" * 25, limit=10))

def test_send_telegram_posts_plain_text_without_parse_mode(stub_urlopen):
    send_telegram("**not markdown**", bot_token="T", chat_id="7")
    body = stub_urlopen.last_json()
    assert body["text"] == "**not markdown**"
    assert body["chat_id"] == "7"
    assert "parse_mode" not in body
    assert "/botT/sendMessage" in stub_urlopen.last_url()

def test_send_telegram_sends_one_request_per_chunk(stub_urlopen):
    send_telegram("y" * 9000, bot_token="T", chat_id="7")
    assert stub_urlopen.call_count >= 3

def test_send_telegram_raises_on_http_error(stub_urlopen_erroring):
    with pytest.raises(Exception):
        send_telegram("hi", bot_token="T", chat_id="7")

def test_summarize_anthropic_style_reads_content_text(stub_urlopen):
    stub_urlopen.respond({"content": [{"text": "a summary"}]})
    out = summarize("Ada: hi", api_key="K", base_url="https://x/v1", model="m", style="anthropic")
    assert out == "a summary"
    assert stub_urlopen.last_url() == "https://x/v1/messages"
    assert stub_urlopen.last_headers()["X-api-key"] == "K"

def test_summarize_openai_style_reads_choices_message(stub_urlopen):
    stub_urlopen.respond({"choices": [{"message": {"content": "a summary"}}]})
    out = summarize("Ada: hi", api_key="K", base_url="https://x/v1", model="m", style="openai")
    assert out == "a summary"
    assert stub_urlopen.last_url() == "https://x/v1/chat/completions"
    assert stub_urlopen.last_headers()["Authorization"] == "Bearer K"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_io_out.py -v`
Expected: FAIL — `catchup.io_out` does not exist.

- [ ] **Step 3: Implement `split_for_telegram`, `send_telegram` and `summarize` in `catchup/io_out.py`**

The summarize prompt asks for a short bulleted summary of a group chat, naming who said what matters; keep it in one module-level constant so it is easy to tune. Both HTTP helpers use `urllib.request.Request` with `Content-Type: application/json` and a timeout.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_io_out.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add catchup/io_out.py tests/test_io_out.py
git commit -m "add LLM summarize and Telegram bot delivery"
```

---

### Task 3: Entry point, failure safety, and setup docs

**Files:**
- Create: `catchup/__main__.py`
- Create: `tests/test_run.py`
- Create: `README.md`

**Interfaces:**
- Consumes: `select_new`, `format_messages`, `read_state`, `write_state` (Task 1); `summarize`, `send_telegram` (Task 2).
- Produces:
  - `run(fetch, summarize_fn, send_fn, state_path: Path) -> str` — the whole decision flow with its IO injected, returning one of `"nothing-new"` or `"sent"`. `fetch()` returns the candidate messages. Advances the state file **only after** `send_fn` returns without raising.
  - `main() -> None` — reads the environment, opens the Telethon client, resolves `TG_GROUP`, reads `unread_count`, fetches that many messages, and calls `run` with the real implementations. Supports `--dry-run`, which prints the summary instead of sending it and leaves the state file untouched.

- [ ] **Step 1: Write the failing tests**

```python
def test_run_sends_nothing_when_no_messages(tmp_path):
    sent = []
    assert run(lambda: [], boom, sent.append, tmp_path / "s.json") == "nothing-new"
    assert sent == []

def test_run_sends_nothing_when_all_messages_already_summarized(tmp_path):
    p = tmp_path / "s.json"; write_state(p, 5)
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
    p = tmp_path / "s.json"; write_state(p, 3)
    with pytest.raises(RuntimeError):
        run(lambda: [fake(9, "hi")], raises, boom, p)
    assert read_state(p) == 3

def test_run_leaves_state_unchanged_when_send_raises(tmp_path):
    p = tmp_path / "s.json"; write_state(p, 3)
    with pytest.raises(RuntimeError):
        run(lambda: [fake(9, "hi")], lambda t: "SUM", raises, p)
    assert read_state(p) == 3
```

`boom` fails if called; `raises` raises `RuntimeError`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run.py -v`
Expected: FAIL — `catchup.__main__` does not exist.

- [ ] **Step 3: Implement `run` and `main` in `catchup/__main__.py`**

`main` reads every variable from the Global Constraints list, exits with a clear message naming any that is missing, and creates the Telethon client with the session path under `~/.local/state/telegram-catchup/`. It must not call `read_history`. `fetch` asks Telethon for `min(unread_count, 200)` messages.

> `shortcut: caps one summary at 200 messages, revisit if the group regularly outruns the cron interval`

- [ ] **Step 4: Run the whole suite**

Run: `pytest -v`
Expected: PASS (all 21 tests)

- [ ] **Step 5: Write `README.md`**

Covers: create a bot with @BotFather and press `/start` on it once; get `api_id`/`api_hash` from my.telegram.org; find your own chat id; `pip install -e .`; first interactive login (`python -m catchup --dry-run`, which prompts for the phone code); the env var list; an hourly cron line; and the warning that the `.session` file is password-grade and that group text is sent to the configured LLM endpoint.

- [ ] **Step 6: Commit**

```bash
git add catchup/__main__.py tests/test_run.py README.md
git commit -m "add entry point with retry-safe state and setup docs"
```

---

### Task 4: Manual verification against the real account

Not automatable — needs a real logged-in Telegram account, so it is the user's step, run with the plan's author watching the output.

- [ ] **Step 1:** With real credentials set, run `python -m catchup --dry-run` and confirm the printed summary matches what is actually unread in the group.
- [ ] **Step 2:** Confirm in a Telegram client that the group is **still unread** after the dry run.
- [ ] **Step 3:** Run `python -m catchup` and confirm the summary arrives in the bot chat and notifies the phone.
- [ ] **Step 4:** Run `python -m catchup` again immediately and confirm nothing is sent.
- [ ] **Step 5:** Record in `README.md` what `unread_count` actually returned for this group (the design flags this as unverified).
