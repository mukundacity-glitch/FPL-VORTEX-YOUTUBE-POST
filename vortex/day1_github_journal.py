"""Optional, private GitHub-backed Day 1 upload journal. No upload logic."""
from __future__ import annotations

import base64
from datetime import datetime
import hashlib
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPOSITORY = "mukundacity-glitch/MY-FPL-DATA"
BRANCH = "day1-upload-state"
REMOTE = "github:MY-FPL-DATA/day1-upload-state"
DIRECTORY = "private/operation-state/day1-upload-journal"
API = f"https://api.github.com/repos/{REPOSITORY}"
LIMIT = 64 * 1024


class RefuseRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def _requester(token):
    opener = build_opener(RefuseRedirect())

    def call(method, path, payload=None, *, optional=False):
        req = Request(API + path, data=None if payload is None else json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + token,
                               "Accept": "application/vnd.github+json",
                               "Content-Type": "application/json",
                               "X-GitHub-Api-Version": "2022-11-28"}, method=method)
        try:
            with opener.open(req, timeout=20) as response:
                raw = response.read(LIMIT + 1)
        except HTTPError as exc:
            if optional and method == "GET" and exc.code == 404:
                return None
            # Never retry a write with an uncertain response. The next run
            # reads durable state and reconciles with YouTube before proceeding.
            raise RuntimeError(f"Day 1 private GitHub journal refused ({method}, HTTP {exc.code})") from None
        except (OSError, URLError):
            raise RuntimeError("Day 1 private GitHub journal temporarily unavailable") from None
        if len(raw) > LIMIT:
            raise RuntimeError("Day 1 private GitHub journal response exceeded its limit")
        return json.loads(raw)

    return call


def _valid(row):
    if not isinstance(row, dict):
        raise ValueError("Invalid Day 1 journal entry")
    state = row.get("status")
    fields = {"status", "at"}
    if state == "video_created":
        fields.add("video_id")
        if not isinstance(row.get("video_id"), str) or not re.fullmatch("[A-Za-z0-9_-]{11}", row["video_id"]):
            raise ValueError("Invalid Day 1 journal video ID")
    elif state != "upload_started":
        raise ValueError("Invalid Day 1 journal state")
    if set(row) != fields or not isinstance(row.get("at"), str):
        raise ValueError("Invalid Day 1 journal fields")
    if datetime.fromisoformat(row["at"].replace("Z", "+00:00")).utcoffset() is None:
        raise ValueError("Day 1 journal time must include timezone")
    return row


def journal(filename, row=None, *, request=None):
    """Claim an upload once; complete with compare-and-swap.

    This backend is not a migration mechanism for unresolved legacy intents.
    """
    if not re.fullmatch(r"fpl-vortex-[A-Za-z0-9_-]{1,175}\.json", filename):
        raise ValueError("Invalid Day 1 journal filename")
    if row is not None:
        _valid(row)
    if request is None:
        token = os.environ.get("FPL_DATA_DAY1_JOURNAL_TOKEN")
        if not token:
            raise RuntimeError("Missing private Day 1 GitHub journal authorization")
        request = _requester(token)
    repo = request("GET", "")
    if repo.get("private") is not True or repo.get("full_name") != REPOSITORY:
        raise RuntimeError("Day 1 journal requires the exact private MY-FPL-DATA repository")
    branch = request("GET", "/branches/" + BRANCH)
    if branch.get("name") != BRANCH:
        raise RuntimeError("Private Day 1 state branch could not be verified")
    filename = f"{DIRECTORY}/{filename}"
    path = "/contents/" + quote(filename, safe="/")
    result = request("GET", path + "?ref=" + BRANCH, optional=True)
    previous = sha = None
    if result is not None:
        if (result.get("path") != filename or result.get("type") != "file"
                or result.get("encoding") != "base64"):
            raise ValueError("Invalid private Day 1 GitHub journal file")
        raw = base64.b64decode("".join(result["content"].split()), validate=True)
        sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if sha != result.get("sha") or len(raw) != result.get("size"):
            raise ValueError("Day 1 GitHub journal file identity mismatch")
        previous = _valid(json.loads(raw))
    if row is None:
        return previous
    if row["status"] == "upload_started":
        if previous is not None:
            raise RuntimeError("Day 1 upload intent already exists; reconcile before retrying")
    else:
        if previous is None:
            raise RuntimeError("Day 1 cannot complete an upload without a saved intent")
        if previous["status"] == "video_created":
            if previous["video_id"] != row["video_id"]:
                raise RuntimeError("Day 1 completed journal conflicts with the new video")
            return None
    put = {"message": "Update private Day 1 upload state [skip ci]", "branch": BRANCH,
           "content": base64.b64encode((json.dumps(row, sort_keys=True) + "\n").encode()).decode()}
    if sha is not None:
        put["sha"] = sha
    result = request("PUT", path, put)
    raw = base64.b64decode(put["content"])
    expected = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if (result.get("content", {}).get("path") != filename
            or result.get("content", {}).get("sha") != expected):
        raise RuntimeError("Day 1 journal write receipt is unverified")
