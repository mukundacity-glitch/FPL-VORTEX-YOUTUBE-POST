"""Explicitly upload only a verified Day 2 review video as Private."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re

from day2.expert_shortlist import write_json
from day2.private_run import _hash


class UploadError(RuntimeError):
    """A diagnostic safe to print; never includes a provider response."""


def validate_render(video, receipt_path):
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if (receipt["kind"] != "day2_private_render" or receipt["draft_only"] is not True
            or receipt["can_publish"] is not False
            or (receipt["width"], receipt["height"], receipt["fps"]) != (3840, 2160, 30)
            or type(receipt["gameweek"]) is not int or not 1 <= receipt["gameweek"] <= 38
            or type(receipt["scenes"]) is not int or receipt["scenes"] < 1):
        raise UploadError("RENDER_RECEIPT_INVALID")
    if video.is_symlink() or _hash(video) != receipt["sha256"]:
        raise UploadError("RENDER_CHECKSUM_MISMATCH")
    return receipt


def stage(stage_name, operation):
    try:
        return operation()
    except UploadError:
        raise
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        suffix = f"_HTTP_{status}" if type(status) is int and 400 <= status <= 599 else ""
        raise UploadError(stage_name + suffix) from None


def verify_channel(service, expected):
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", expected):
        raise UploadError("CHANNEL_CONFIGURATION_INVALID")
    response = service.channels().list(
        part="id,contentDetails", mine=True,
        fields="items(id,contentDetails/relatedPlaylists/uploads)",
    ).execute(num_retries=2)
    matches = response.get("items") or []
    if len(matches) != 1 or matches[0]["id"] != expected:
        raise UploadError("CHANNEL_MISMATCH")
    uploads = matches[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not uploads:
        raise UploadError("CHANNEL_UPLOADS_UNAVAILABLE")
    return uploads


def reconcile(service, playlist_id, marker):
    token, seen, found = None, set(), set()
    for _ in range(100):
        page = service.playlistItems().list(
            part="contentDetails", playlistId=playlist_id, maxResults=50,
            pageToken=token, fields="nextPageToken,items(contentDetails/videoId)",
        ).execute(num_retries=2)
        ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
        if ids:
            response = service.videos().list(
                part="snippet", id=",".join(ids), fields="items(id,snippet/tags)",
            ).execute(num_retries=2)
            found.update(item["id"] for item in response.get("items", [])
                         if marker in (item["snippet"].get("tags") or []))
        token = page.get("nextPageToken")
        if not token:
            if len(found) > 1:
                raise UploadError("MULTIPLE_MATCHING_UPLOADS")
            return next(iter(found), None)
        if token in seen:
            raise UploadError("UPLOAD_HISTORY_INCOMPLETE")
        seen.add(token)
    raise UploadError("UPLOAD_HISTORY_INCOMPLETE")


def confirm_private(service, video_id, expected, title, marker):
    items = service.videos().list(
        part="snippet,status", id=video_id,
        fields="items(id,snippet(channelId,title,tags),status(privacyStatus,uploadStatus))",
    ).execute(num_retries=3).get("items") or []
    if len(items) != 1:
        raise UploadError("UPLOAD_READBACK_NOT_READY")
    item = items[0]
    snippet, status = item["snippet"], item["status"]
    if (item["id"] != video_id or snippet["channelId"] != expected
            or snippet["title"] != title or marker not in (snippet.get("tags") or [])):
        raise UploadError("UPLOAD_READBACK_IDENTITY_MISMATCH")
    if status.get("privacyStatus") != "private":
        raise UploadError("UPLOAD_READBACK_NOT_PRIVATE")
    if status.get("uploadStatus") not in {"uploaded", "processed"}:
        raise UploadError("UPLOAD_READBACK_NOT_READY")


def upload(service, video, render_receipt, ledger, expected, media_factory):
    receipt = stage("RENDER_RECEIPT_INVALID", lambda: validate_render(video, render_receipt))
    marker = "fplv-day2-review-" + receipt["sha256"]
    title = f"FPL VORTEX | GW{receipt['gameweek']} Day 2 | Private Review"
    expected_entry = {"sha256": receipt["sha256"], "channel_id": expected, "marker": marker}
    if ledger.is_symlink():
        raise UploadError("UPLOAD_LEDGER_UNSAFE")
    previous = None
    if ledger.exists():
        previous = stage("UPLOAD_LEDGER_INVALID", lambda: json.loads(ledger.read_text()))
        if any(previous.get(k) != v for k, v in expected_entry.items()):
            raise UploadError("UPLOAD_LEDGER_MISMATCH")
    playlist = stage("CHANNEL_CHECK_FAILED", lambda: verify_channel(service, expected))
    video_id = (previous or {}).get("video_id")
    if not video_id:
        video_id = stage("UPLOAD_RECONCILIATION_FAILED", lambda: reconcile(service, playlist, marker))
    if not video_id:
        if previous:
            raise UploadError("UPLOAD_ATTEMPT_UNRESOLVED_DO_NOT_RETRY_BLIND")
        ledger.parent.mkdir(parents=True, exist_ok=True)
        # A durable exclusive intent prevents a second process from creating duplicates.
        try:
            with ledger.open("x", encoding="utf-8") as stream:
                json.dump({**expected_entry, "status": "insert_started"}, stream)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            raise UploadError("UPLOAD_ALREADY_IN_PROGRESS") from None
        body = {
            "snippet": {"title": title, "tags": [marker],
                        "description": "Private Day 2 review. Observed FPL evidence only."},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
        }

        def insert():
            request = service.videos().insert(
                part="snippet,status", body=body, notifySubscribers=False,
                media_body=media_factory(str(video)),
            )
            for _ in range(4096):
                _, response = request.next_chunk(num_retries=0)
                if response is not None:
                    return response["id"]
            raise UploadError("UPLOAD_CHUNK_LIMIT_EXCEEDED")

        video_id = stage("PRIVATE_UPLOAD_FAILED", insert)
    if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise UploadError("UPLOAD_RESPONSE_ID_INVALID")
    pending = {**expected_entry, "video_id": video_id, "status": "verification_pending"}
    write_json(ledger, pending)
    stage("UPLOAD_READBACK_FAILED", lambda: confirm_private(service, video_id, expected, title, marker))
    verified = {**pending, "status": "private_upload_verified", "privacy": "private",
                "studio_url": f"https://studio.youtube.com/video/{video_id}/edit"}
    write_json(ledger, verified)
    return verified


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("video", "render-receipt", "ledger"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--confirm-private", action="store_true", required=True)
    args = cli.parse_args()
    try:
        from googleapiclient.http import MediaFileUpload
        from vortex.youtube_private_upload import _youtube_service
        stage("RENDER_RECEIPT_INVALID", lambda: validate_render(args.video, args.render_receipt))
        channel = os.environ.get("YOUTUBE_CHANNEL_ID", "")
        if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel):
            raise UploadError("CHANNEL_CONFIGURATION_INVALID")
        service = stage("OAUTH_PREFLIGHT_FAILED", _youtube_service)
        result = upload(service, args.video, args.render_receipt, args.ledger, channel,
                        lambda path: MediaFileUpload(path, mimetype="video/mp4",
                                                     chunksize=8 * 1024 * 1024, resumable=True))
        print(result["studio_url"])
    except UploadError as exc:
        cli.exit(1, f"Day 2 private upload stopped: {exc}\n")
    except (ImportError, OSError, KeyError, ValueError, TypeError):
        cli.exit(1, "Day 2 private upload stopped: LOCAL_UPLOAD_CONFIGURATION_INVALID\n")


if __name__ == "__main__":
    main()
