"""Fail closed before Day 1 forecasts until a canonical renderer is verified.

Read the authoritative private catalog at one immutable MY-FPL-DATA revision.
Never turn a catalog flag, observed data, or a research artifact into a release.
Remove this pre-cutover hold only when a verified selected-release consumer
feeds both Day 1 forecast paths without running the local engines.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPO = "mukundacity-glitch/MY-FPL-DATA"
ROOT = f"https://api.github.com/repos/{REPO}"
CATALOG = "consumer/consumer.json"
COMMIT = re.compile(r"[0-9a-f]{40}")
MESSAGES = {
    "MASTER_NOT_RELEASED": "MY-FPL-DATA has not released selected V3 forecasts for production.",
    "DAY1_CONSUMER_NOT_VERIFIED": "A master release may be available, but neither Day 1 forecast path has a verified V3 consumer yet.",
    "MASTER_CONTRACT_INVALID": "The MY-FPL-DATA catalog did not pass integrity or compatibility checks.",
    "MASTER_READ_UNAVAILABLE": "Day 1 could not read the MY-FPL-DATA catalog with its current credentials.",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def _read(path, token, *, sleep=time.sleep, max_bytes=131072):
    opener = build_opener(NoRedirect())
    for retry in range(3):
        request = Request(ROOT + path, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "FPL-Vortex-Day-1",
        })
        try:
            with opener.open(request, timeout=12) as r:
                raw = r.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise ValueError("Master response exceeds size limit")
                return json.loads(raw)
        except HTTPError as err:
            if err.code not in (429, 500, 502, 503, 504) or retry == 2:
                raise
        except (URLError, TimeoutError):
            if retry == 2:
                raise
        sleep(2 ** retry)
    raise OSError("Unreachable retry state")


def readiness(token, *, read=_read):
    if not token:
        return "MASTER_READ_UNAVAILABLE", None
    pinned = None
    try:
        pinned = read("/branches/main", token)["commit"]["sha"]
        if not isinstance(pinned, str) or not COMMIT.fullmatch(pinned):
            raise ValueError("Invalid master revision")
        record = read(f"/contents/{CATALOG}?ref={pinned}", token)
        if record.get("encoding") != "base64" or record.get("path") != CATALOG:
            raise ValueError("Unexpected master catalog")
        raw = base64.b64decode("".join(record["content"].split()), validate=True)
        if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != record["sha"]:
            raise ValueError("Catalog blob digest mismatch")
        cat = json.loads(raw)
        if type(cat["version"]) is not int or cat["version"] != 1 or cat["repository"] != REPO:
            raise ValueError("Unsupported master catalog")
        if type(cat["production_workflows_changed"]) is not bool:
            raise ValueError("Invalid master workflow status")
        selected = cat["selected_v3"]
        if selected == "not_released_by_this_contract" and cat["production_workflows_changed"] is False:
            return "MASTER_NOT_RELEASED", pinned
        # No approved live payload exists to verify the two Day 1 mappers.
        # Do not authorize the legacy job on the basis of a changed catalog.
        return "DAY1_CONSUMER_NOT_VERIFIED", pinned
    except (OSError, TimeoutError):
        return "MASTER_READ_UNAVAILABLE", pinned if isinstance(pinned, str) and COMMIT.fullmatch(pinned) else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return "MASTER_CONTRACT_INVALID", None


def main():
    code, revision = readiness(os.environ.get("FPL_DATA_READ_TOKEN"))
    reason = f"{code}: {MESSAGES[code]} No local forecast or upload will run."
    if revision:
        reason += f" Master catalog: {revision}."
    print(f"::error::{reason}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write(f"- Day 1 forecast held: {reason}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())

