"""Validated, cached external reads with rate limiting and sanitized failures."""
from __future__ import annotations

import hashlib
import json
import time
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import requests


@dataclass
class Feed:
    """A payload retains its real retrieval time when a stale fallback is used."""
    data: Any
    as_of_utc: str
    stale: bool
    source: str


class Client:
    """Single-process courtesy limiter; callers supply schema validation before caching."""

    def __init__(self, directory: Path, config: dict, now: datetime | None = None):
        self.root, self.config = directory, config
        directory.mkdir(parents=True, exist_ok=True)
        self.now = now or datetime.now(timezone.utc)
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "FPL-VORTEX-FDR/1.0 (12-hour analytics)"
        self.last_call = 0.0
        self.lock = threading.Lock()
        self.feeds: dict[str, Feed] = {}
        self.errors: list[str] = []

    def request(self, url: str, *, params: dict | None = None, binary: bool = False) -> Any:
        """Retry transient failures and respect Retry-After; never log URLs containing keys."""
        safe = urlsplit(url).netloc + urlsplit(url).path
        for attempt in range(self.config["attempts"]):
            with self.lock:
                time.sleep(max(0, self.config["request_interval_seconds"] - (time.monotonic() - self.last_call)))
                self.last_call = time.monotonic()
            try:
                response = self.session.get(url, params=params, timeout=self.config["timeout_seconds"])
                if response.status_code in (429, 500, 502, 503, 504):
                    delay = self.config["backoff_seconds"] * 2 ** attempt
                    retry = response.headers.get("Retry-After")
                    if retry:
                        try:
                            delay = max(delay, float(retry))
                        except ValueError:
                            delay = max(delay, (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds())
                    if attempt + 1 < self.config["attempts"]:
                        time.sleep(max(0, delay))
                        continue
                response.raise_for_status()
                return response.content if binary else response.json()
            except (requests.RequestException, ValueError):
                if attempt + 1 == self.config["attempts"] or ("response" in locals() and 400 <= response.status_code < 500 and response.status_code != 429):
                    raise RuntimeError(f"Feed unavailable: {safe}") from None
                time.sleep(self.config["backoff_seconds"] * 2 ** attempt)
        raise RuntimeError(f"Feed unavailable: {safe}")

    def feed(self, name: str, url: str, kind: str, validate: Callable, *, params: dict | None = None, allow_stale: bool = True) -> Feed:
        """Keep the last good cache on HTTP errors, malformed JSON or invalid schemas."""
        path = self.root / (hashlib.sha256(name.encode()).hexdigest() + ".json")
        cached = None
        try:
            cached = json.loads(path.read_text())
            validate(cached["data"])
            age = (self.now - datetime.fromisoformat(cached["as_of_utc"])).total_seconds()
            if not 0 <= age:
                cached = None
            elif age <= self.config["ttl_seconds"][kind]:
                result = Feed(cached["data"], cached["as_of_utc"], False, url)
                self.feeds[name] = result
                return result
        except (OSError, ValueError, KeyError, TypeError):
            cached = None
        try:
            data = self.request(url, params=params)
            validate(data)
            result = Feed(data, datetime.now(timezone.utc).isoformat(), False, url)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"data": data, "as_of_utc": result.as_of_utc}))
            tmp.replace(path)
        except (RuntimeError, ValueError, KeyError, TypeError):
            self.errors.append(f"{name}: live payload unavailable or invalid")
            if not cached or not allow_stale or age > self.config["max_stale_seconds"]:
                raise RuntimeError(f"No usable last-good payload for {name}") from None
            result = Feed(cached["data"], cached["as_of_utc"], True, url)
        self.feeds[name] = result
        return result

    def get(self, url: str, required: bool = True, **_: Any) -> Any:
        """Compatibility interface for the checksum-pinned VORTEX source adapter."""
        return self.request(url)


def bootstrap(payload: Any) -> None:
    """Reject incomplete club/event/player identities before replacing a cache."""
    for key in ("teams", "events", "elements"):
        if not isinstance(payload, dict) or not isinstance(payload.get(key), list) or not payload[key]:
            raise ValueError(f"Invalid bootstrap {key}")
        ids = [int(row["id"]) for row in payload[key]]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate bootstrap {key}")
    for event in payload["events"]:
        datetime.fromisoformat(event["deadline_time"].replace("Z", "+00:00"))


def fixtures(payload: Any) -> None:
    """Validate fixture identity, results, event assignments and dates."""
    if not isinstance(payload, list) or not payload:
        raise ValueError("Empty fixture list")
    ids = set()
    for row in payload:
        fid = int(row["id"])
        if fid in ids or int(row["team_h"]) == int(row["team_a"]):
            raise ValueError("Duplicate or invalid fixture")
        ids.add(fid)
        if row.get("event") is not None and int(row["event"]) < 1:
            raise ValueError("Invalid event")
        if row.get("finished") and any(row.get(k) is None for k in ("team_h_score", "team_a_score")):
            raise ValueError("Finished fixture without a result")
        if row.get("kickoff_time"):
            datetime.fromisoformat(row["kickoff_time"].replace("Z", "+00:00"))
