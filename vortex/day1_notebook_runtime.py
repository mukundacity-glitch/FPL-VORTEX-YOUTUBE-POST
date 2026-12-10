"""Targeted runtime patch for the protected Day 1 notebook's FPL HTTP session.

The canonical 33-cell source remains byte-for-byte unchanged. The execution
runner applies this exact, idempotent transport-only substitution in memory,
using the same public-API headers as the standalone preflight.
"""

LEGACY_SESSION = '''session.headers.update({
        "User-Agent": "FPL-VORTEX/2.0",
        "Accept": "application/json",
    })'''

BROWSER_SESSION = '''from vortex.day1_preflight import FPL_REQUEST_HEADERS
    session.headers.update(FPL_REQUEST_HEADERS)'''


def patch_day1_fpl_session(source: str) -> str:
    if not isinstance(source, str):
        raise TypeError("Day 1 notebook source must be text")
    if BROWSER_SESSION in source:
        return source
    count = source.count(LEGACY_SESSION)
    if count != 1:
        raise RuntimeError(
            "Day 1 FPL transport patch expected one protected notebook session, "
            f"found {count}"
        )
    return source.replace(LEGACY_SESSION, BROWSER_SESSION, 1)
