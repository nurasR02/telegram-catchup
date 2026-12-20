import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest


def fake(msg_id, text, sender="Ada"):
    """Stand-in for a Telethon Message: only the attributes our code reads."""
    sender_obj = SimpleNamespace(first_name=sender) if sender is not None else None
    return SimpleNamespace(id=msg_id, text=text, sender=sender_obj)


class _StubUrlopen:
    """Records the requests our code makes and returns canned JSON. No network."""

    def __init__(self, error=None):
        self.requests = []
        self.payload = {"ok": True}
        self.error = error

    def respond(self, payload):
        self.payload = payload

    def __call__(self, request, *args, **kwargs):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return _StubResponse(json.dumps(self.payload).encode())

    @property
    def call_count(self):
        return len(self.requests)

    def last_url(self):
        return self.requests[-1].full_url

    def last_headers(self):
        return dict(self.requests[-1].headers)

    def last_json(self):
        return json.loads(self.requests[-1].data.decode())


class _StubResponse:
    def __init__(self, body):
        self._body = body
        self.status = 200

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def stub_urlopen(monkeypatch):
    stub = _StubUrlopen()
    monkeypatch.setattr(urllib.request, "urlopen", stub)
    return stub


@pytest.fixture
def stub_urlopen_erroring(monkeypatch):
    error = urllib.error.HTTPError("https://x", 400, "Bad Request", {}, None)
    stub = _StubUrlopen(error=error)
    monkeypatch.setattr(urllib.request, "urlopen", stub)
    return stub
