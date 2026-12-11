"""Bounded retry policy for Day 3 public JSON feeds."""
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def _retry_after(value: str | None) -> float:
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0


def fetch_json(request: urllib.request.Request, service: str):
    for attempt in range(3):
        delay = 2 ** attempt
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response), dict(response.headers)
        except urllib.error.HTTPError as error:
            status = error.code
            retryable = status in (408, 429, 500, 502, 503, 504)
            retry_after = _retry_after(error.headers.get("Retry-After")) if error.headers else 0
            if not retryable or attempt == 2 or retry_after > 30:
                raise OSError(f"{service} HTTP {status}") from None
            delay = max(delay, retry_after)
        except (OSError, ValueError):
            if attempt == 2:
                raise OSError(f"{service} unavailable or returned invalid JSON") from None
        time.sleep(delay)
