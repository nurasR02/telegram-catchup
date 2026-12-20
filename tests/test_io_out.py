import pytest

from catchup.io_out import send_telegram, split_for_telegram, summarize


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


def test_split_for_telegram_counts_utf16_units_not_characters():
    # Telegram counts UTF-16 code units; each non-BMP emoji costs 2.
    text = "\n".join("X" * 60 + "\U0001f600" * 20 for _ in range(60))
    chunks = split_for_telegram(text)
    assert all(len(c.encode("utf-16-le")) // 2 <= 4096 for c in chunks)
