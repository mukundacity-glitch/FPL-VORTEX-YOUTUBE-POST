"""Canonical official FPL endpoint transport for Day 1 snapshots.

Use the existing production headers and bounded error handling. Do not append
undocumented query parameters, switch providers, or reuse old data on failure.
"""
from __future__ import annotations

import re
from urllib.request import Request

from .snapshot import API


def fetch_json(path):
    if not isinstance(path, str) or not (
        path in ("/bootstrap-static/", "/fixtures/")
        or re.fullmatch(r"/event/[1-9][0-9]*/live/", path)
    ):
        raise ValueError("Unexpected official snapshot endpoint")
    from vortex.day1_preflight import FPL_REQUEST_HEADERS, _fetch_json
    request = Request(API + path, headers=FPL_REQUEST_HEADERS)
    return _fetch_json(request, f"FPL {path}")
