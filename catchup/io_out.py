"""Outbound IO: ask an LLM for the summary, hand the summary to the bot."""

import json
import urllib.request

TELEGRAM_LIMIT = 4096

PROMPT = (
    "Below is a transcript of messages from a group chat the reader missed.\n"
    "Summarize it as a short bulleted list, newest topics last. Say who said\n"
    "what when it matters, name any decision, question or thing asked of the\n"
    "reader, and skip small talk. Plain text only, no Markdown.\n\n"
    "Transcript:\n"
)


def _post_json(url, payload, headers, timeout=60):
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST"
    )
    request.add_header("Content-Type", "application/json")
    for name, value in headers.items():
        request.add_header(name, value)
    # urlopen raises HTTPError on any non-2xx, which is the error handling we want.
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def summarize(transcript, *, api_key, base_url, model, style):
    """One LLM call. `style` is 'anthropic' or any OpenAI-compatible endpoint."""
    messages = [{"role": "user", "content": PROMPT + transcript}]
    if style == "anthropic":
        body = _post_json(
            f"{base_url}/messages",
            {"model": model, "max_tokens": 1024, "messages": messages},
            {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        )
        return body["content"][0]["text"]
    if style == "openai":
        body = _post_json(
            f"{base_url}/chat/completions",
            {"model": model, "messages": messages},
            {"Authorization": f"Bearer {api_key}"},
        )
        return body["choices"][0]["message"]["content"]
    raise ValueError(f"unknown LLM_STYLE: {style!r} (expected 'anthropic' or 'openai')")


def split_for_telegram(text, limit=TELEGRAM_LIMIT):
    """Telegram rejects a sendMessage body over `limit` characters."""
    chunks, current = [], ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if not current:
            current = line
        elif len(current) + 1 + len(line) <= limit:
            current = f"{current}\n{line}"
        else:
            chunks.append(current)
            current = line
    if current:
        chunks.append(current)
    return chunks or [""]


def send_telegram(text, *, bot_token, chat_id):
    """Deliver the summary to the user's own bot chat, one request per chunk."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    for chunk in split_for_telegram(text):
        # No parse_mode: a stray * or _ in a message would make Telegram reject it.
        _post_json(url, {"chat_id": chat_id, "text": chunk}, {})
