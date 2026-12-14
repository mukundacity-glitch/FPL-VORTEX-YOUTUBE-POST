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


# Scope the capture change to the existing Cell 17 review renderer. Preserve
# all 33 original notebook cells and the independent frame-hash QA.
REVIEW_CAPTURE_PATCHES = (
    (
        'round(min(last_t, start + 0.05), 6),',
        'round(min(last_t, math.ceil(start * 1e6) / 1e6), 6),',
    ),
    (
        'await page.evaluate("t => window.__seek(t)", float(timeline_t))',
        'await page.evaluate("t => window.__vxSeekFrame(t)", float(timeline_t))',
    ),
    (
        '"t => window.__seek(t)",\n                    float(final_times[2]),',
        '"t => window.__vxSeekFrame(t)",\n                    float(final_times[2]),',
    ),
)


def patch_day1_review_capture(source: str) -> str:
    """Use the settled review clock for actual screenshots, not copied frames."""
    if not isinstance(source, str):
        raise TypeError("Day 1 notebook source must be text")
    for before, after in REVIEW_CAPTURE_PATCHES:
        if source.count(before) == 0 and source.count(after) == 1:
            continue
        if source.count(before) != 1 or source.count(after) != 0:
            raise RuntimeError("Day 1 review capture source contract changed")
        source = source.replace(before, after, 1)
    return source
