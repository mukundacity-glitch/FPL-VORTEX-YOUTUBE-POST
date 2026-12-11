import io
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from day3 import http_retry
from day3.log_filter import redact


def test_rate_limit_delays_then_retries(monkeypatch):
    replies = iter([HTTPError("https://example.test", 429, "", {"Retry-After": "7"}, None),
                    io.BytesIO(b'{"events": []}')])
    delays = []

    def open_url(*args, **kwargs):
        reply = next(replies)
        if isinstance(reply, HTTPError):
            raise reply
        reply.headers = {}
        return reply

    monkeypatch.setattr(http_retry.urllib.request, "urlopen", open_url)
    monkeypatch.setattr(http_retry.time, "sleep", delays.append)
    assert http_retry.fetch_json(Request("https://example.test"), "FPL")[0] == {"events": []}
    assert delays == [7]


def test_long_rate_limit_fails_without_leaking_request_url(monkeypatch):
    url = "https://example.test/?apiKey=do-not-expose"

    def open_url(*args, **kwargs):
        raise HTTPError(url, 429, "", {"Retry-After": "60"}, None)

    monkeypatch.setattr(http_retry.urllib.request, "urlopen", open_url)
    with pytest.raises(OSError, match="^Odds HTTP 429$"):
        http_retry.fetch_json(Request(url), "Odds")


def test_safe_logging_redacts_query_and_oauth_tokens():
    line = '::warning:: https://example.test/?apiKey=fixture-key&test=ok Bearer google-token {"refresh_token":"another-token"}'
    result = redact(line, ("fixture-key",))
    assert result.startswith(" ::")
    assert all(value not in result for value in ("fixture-key", "google-token", "another-token"))
    assert "test=ok" in result
