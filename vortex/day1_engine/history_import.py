"""Read-only private archive acquisition; never stores raw data in public Git."""
from __future__ import annotations

import argparse
import base64
import binascii
import errno
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .history import load_history

SOURCE = "https://api.github.com/repos/mukundacity-glitch/MY-FPL-DATA"
MAX_RESPONSE = 32 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A private credential must not be forwarded to a different host.
        return None


def read_json(url, token):
    request = Request(url, headers={"Authorization": "Bearer " + token,
                                    "Accept": "application/vnd.github+json",
                                    "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with build_opener(NoRedirect).open(request, timeout=45) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as exc:
        raise RuntimeError(f"Private archive read failed: HTTP {exc.code}") from None
    if len(raw) > MAX_RESPONSE:
        raise ValueError("Private archive response exceeds configured bound")
    return json.loads(raw)


def _get_file(name, revision, token, getter):
    payload = getter(f"{SOURCE}/contents/independent_data/archive/{name}?ref={revision}", token)
    if payload.get("type") != "file":
        raise ValueError("Expected a private archive file")
    if payload.get("encoding") != "base64":
        blob = payload.get("sha")
        if not isinstance(blob, str) or not re.fullmatch(r"[0-9a-f]{40}", blob):
            raise ValueError("Invalid archive blob identifier")
        payload = getter(f"{SOURCE}/git/blobs/{blob}", token)
    if payload.get("encoding") != "base64" or not isinstance(payload.get("content"), str):
        raise ValueError("Private archive content unavailable")
    try:
        return base64.b64decode("".join(payload["content"].split()), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Malformed private archive content") from exc


def acquire(revision, output, token, *, getter=read_json):
    """Validate an exact source revision and store its bytes once, in private local storage."""
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Supply an exact 40-character Git commit")
    if not token or any(char.isspace() for char in token):
        raise ValueError("A read-only private repository credential is required")
    output = Path(output).resolve()
    if output.is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("Private archive must be stored outside the public checkout")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    receipt = _get_file("status.json", revision, token, getter)
    raw = _get_file("latest.json.gz", revision, token, getter)
    digest = hashlib.sha256(raw).hexdigest()
    destination = output / digest
    with tempfile.TemporaryDirectory(prefix=".day1-history-", dir=output) as temporary:
        folder = Path(temporary)
        for name, data in (("latest.json.gz", raw), ("status.json", receipt)):
            path = folder / name
            path.write_bytes(data)
            path.chmod(0o600)
        load_history(folder / "latest.json.gz", folder / "status.json")
        try:
            folder.rename(destination)
        except OSError as exc:
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                raise
            if any((destination / name).read_bytes() != value for name, value in
                   (("latest.json.gz", raw), ("status.json", receipt))):
                raise ValueError("Existing historical archive differs") from None
    return destination


def main():
    parser = argparse.ArgumentParser(description="Private, historical-only import")
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    token = os.getenv("DAY1_HISTORY_READ_TOKEN", "")
    acquire(args.revision, args.output, token)
    # Do not emit archive payload, credentials, or private storage path to public logs.
    print("Verified historical archive admitted to private local storage.")


if __name__ == "__main__":
    main()
