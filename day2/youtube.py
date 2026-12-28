from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any

from .common import read_json, required_file, utc_now, write_json_atomic
from .delivery_qa import MAX_AVERAGE_DRIFT, verify_delivery


DEFAULT_OUTPUT_ROOT = Path("/content/drive/MyDrive/FPL_VORTEX/Day_2")
DEFAULT_CONFIG = Path(__file__).with_name("metadata.json")
VIDEO_NAME = "FPL_VORTEX_DAY2_PRIVATE_REVIEW.mp4"
MEDIA_REPORT_NAME = "day2_media_qa.json"
PACKAGE_NAME = "day2_youtube_package.json"
REPORT_NAME = "day2_youtube_private_upload.json"

YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
YOUTUBE_PRIVACY_STATUS = "private"
PRIVATE_POLICY = {
    "privacy_status": "private",
    "notify_subscribers": False,
    "automatic_publish": False,
    "automatic_schedule": False,
    "manual_publication_required": True,
}


def _required_env(name: str) -> str:
    value = (os.environ.get(name) or "").strip()
    if not value:
        raise RuntimeError(f"Missing required GitHub secret: {name}")
    return value


def _probe_video(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,avg_frame_rate",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    streams = payload.get("streams") or []
    if len(streams) != 1:
        raise RuntimeError(f"Expected one video stream in {path}; found {len(streams)}")
    stream = streams[0]
    rate = str(stream.get("avg_frame_rate") or "0/1")
    try:
        numerator, denominator = rate.split("/", 1)
        fps = float(numerator) / float(denominator)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 0.0
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "codec": str(stream.get("codec_name") or ""),
        "fps": fps,
        "duration": float(payload.get("format", {}).get("duration") or 0.0),
    }


def _parse_video_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise RuntimeError(
            f"video_date must use YYYY-MM-DD, received {value!r}"
        ) from exc
    return parsed


def _render_metadata(config: dict[str, Any], video_date: str, *, scene_context: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_video_date(video_date)
    topic = str(config.get("topic") or "").strip()
    summary = str(config.get("summary") or "").strip()
    title_template = str(config.get("title_template") or "").strip()
    description_template = str(config.get("description_template") or "").strip()
    if not all((topic, summary, title_template, description_template)):
        raise RuntimeError("Day 2 metadata config is incomplete")

    values = {
        "video_date": parsed.isoformat(),
        "month_name": parsed.strftime("%B"),
        "day_2digit": parsed.strftime("%d"),
        "topic": topic,
        "summary": summary,
        "gameweek": scene_context["gameweek"],
    }
    title = title_template.format(**values)
    description = description_template.format(**values)
    if "transfer_sections" in scene_context:
        title=title_template.format(**{**values,"topic":"BUY, SELL & HOLD"})
        description=("GW"+str(scene_context["gameweek"])+" • FPL VORTEX Day 2: 30 transfer decisions, animated player cards, recent form and the next five gameweeks. All forecasts are estimates, not guaranteed returns. Shortlist informed by public editorial calls; original analytical commentary uses MY-FPL-DATA.\n\n"
                     +"\n".join(k+": "+", ".join(p["name"]+(f" ({p['verdict']})" if p.get("verdict",k)!=k else "") for p in v) for k,v in scene_context["transfer_sections"].items())
                     +"\nEditorial discovery: https://crowdfpl.com/experts/\n#FPL #FantasyPremierLeague #FPLVORTEX")
    else:
        featured = scene_context["expected_minutes_players"]
        differ = scene_context["differential_players"]
        description += ("\n\nGW" + str(scene_context["gameweek"])
                        + " | VORTEX model minutes shortlist: "
                        + ", ".join(str(p["name"]) for p in featured)
                        + "\nGW" + str(scene_context["gameweek"])
                        + " | VORTEX differential shortlist: "
                        + ", ".join(str(p["name"]) for p in differ)
                        + "\nExpected points and minutes are forecasts, not guaranteed returns.")
        from .editorial import youtube_credits
        description += youtube_credits(scene_context["gameweek"])
    hashtags = [str(item).strip() for item in config.get("hashtags") or [] if str(item).strip()]
    tags = [str(item).strip() for item in config.get("tags") or [] if str(item).strip()]
    if "transfer_sections" in scene_context:
        tags = ["FPL","Fantasy Premier League","Premier League","FPL VORTEX","FPL Gameweek","FPL Transfers","Buy Sell Hold","Expected Points"]

    if len(title) > 100:
        raise RuntimeError(f"YouTube title exceeds 100 characters: {len(title)}")
    if f"GW{scene_context['gameweek']}" not in title:
        raise RuntimeError("Day 2 title must display current verified Gameweek")
    if "Day 2" not in title:
        raise RuntimeError("Day 2 title must visibly identify Day 2")
    if parsed.strftime("%B") not in title or parsed.strftime("%d") not in title:
        raise RuntimeError("Day 2 title must include the configured month and day")
    if len(description.encode("utf-8")) > 5000:
        raise RuntimeError("YouTube description exceeds 5,000 UTF-8 bytes")
    if not hashtags or "#FPL" not in hashtags:
        raise RuntimeError("Day 2 hashtags must include #FPL")

    return {
        "video_date": parsed.isoformat(),
        "gameweek": scene_context["gameweek"],
        "title": title,
        "description": description,
        "hashtags": hashtags,
        "tags": tags,
        "category_id": str(config.get("category_id") or "17"),
        "language": str(config.get("language") or "en-GB"),
        "recommended_visibility": "Private",
        "made_for_kids": False,
        "notify_subscribers_before_manual_publish": False,
        "day": 2,
    }


def render_identity(root: Path, gameweek: int) -> tuple[str, str]:
    from .shared import SPECS
    quality = os.environ.get("DAY2_QUALITY", "final")
    context = read_json(root / "Data/day2_edition.json", "Day 2 edition")
    season = context.get("season")
    if quality not in SPECS or not isinstance(season, str) or not re.fullmatch(r"20\d{2}-\d{2}", season):
        raise RuntimeError("Day 2 quality or season identity is invalid")
    if context.get("gameweek") != gameweek:
        raise RuntimeError("Day 2 media differs from the frozen edition")
    return quality, f"fplv-day2-{season}-gw{gameweek:02d}-{quality}"


def manual_run_tag() -> str | None:
    """Stable for retries, unique for each deliberate GitHub workflow dispatch."""
    run_id = os.environ.get("GITHUB_RUN_ID", "").strip()
    if not run_id:
        return None
    if not re.fullmatch(r"[0-9]+", run_id):
        raise RuntimeError("Invalid GitHub run identity")
    return f"fplv-day2-run-{run_id}"


def measure_mode(probe, quality):
    from .shared import SPECS
    width, height, fps = SPECS[quality]
    return ((probe["width"], probe["height"]) == (width, height)
            and abs(probe["fps"] - fps) <= float(MAX_AVERAGE_DRIFT) and probe["codec"] == "h264")


def build_package(
    output_root: Path,
    config_path: Path,
    video_date_override: str | None,
) -> dict[str, Any]:
    output_root = output_root.resolve()
    config = read_json(config_path.resolve(), "Day 2 metadata config")
    configured_date = str(video_date_override or "").strip()
    if not configured_date:
        configured_date = datetime.now(ZoneInfo("America/New_York")).date().isoformat()

    video = required_file(output_root / "MP4" / VIDEO_NAME, "Day 2 review MP4")
    media_report = read_json(
        output_root / "Data" / MEDIA_REPORT_NAME,
        "Day 2 media QA",
    )
    if media_report.get("passed") is not True:
        raise RuntimeError("Day 2 media QA has not passed")

    probe = _probe_video(video)
    from .release_contract import verify_current_scene_package
    scene_context = verify_current_scene_package(output_root)
    metadata = _render_metadata(config, configured_date, scene_context=scene_context)
    quality, edition_key = render_identity(output_root, scene_context["gameweek"])
    if quality == "draft":
        metadata["title"] = "[DRAFT] " + metadata["title"]
    metadata["tags"] = [*metadata["tags"], edition_key]
    run_tag = manual_run_tag()
    if run_tag is not None:
        metadata["tags"].append(run_tag)
    from .shared import SPECS
    delivery = verify_delivery(video, SPECS[quality])
    upload_ready = True

    package = {
        "version": "FPL-VORTEX-DAY2-YOUTUBE-PRIVATE-V1",
        "generated_at": utc_now(),
        "manual_upload_only": False,
        "youtube_api_upload_enabled": True,
        "automatic_publication_enabled": False,
        "upload_policy": dict(PRIVATE_POLICY),
        "upload_ready": upload_ready,
        "quality": quality,
        "edition_key": edition_key,
        "run_tag": run_tag,
        "video": {
            "file": str(video),
            "resolution": [probe["width"], probe["height"]],
            "codec": probe["codec"],
            "fps": delivery["nominal_fps"],
            "average_fps": delivery["average_fps"],
            "duration_seconds": probe["duration"],
        },
        "metadata": metadata,
        "model_context": scene_context,
        "studio_checklist": [
            "The GitHub workflow may upload this Day 2 MP4 only as Private.",
            "Review title, description, tags, thumbnail, and video in YouTube Studio.",
            "No workflow step may schedule or make the video Public or Unlisted.",
            "Change visibility manually in YouTube Studio only after review.",
        ],
    }
    package_path = output_root / "Data" / PACKAGE_NAME
    write_json_atomic(package_path, package)

    print("[DAY 2 YOUTUBE] Metadata package: PASS")
    print(f"[DAY 2 YOUTUBE] Title: {metadata['title']}")
    print("[DAY 2 YOUTUBE] Privacy: private")
    print(f"[DAY 2 YOUTUBE] Upload-ready {quality}: {upload_ready}")
    print(f"[DAY 2 YOUTUBE] Package: {package_path}")
    return package


def _validate_package(output_root: Path) -> dict[str, Any]:
    package_path = output_root / "Data" / PACKAGE_NAME
    package = read_json(package_path, "Day 2 YouTube package")

    if package.get("manual_upload_only") is not False:
        raise RuntimeError("Day 2 package is not enabled for private API upload")
    if package.get("youtube_api_upload_enabled") is not True:
        raise RuntimeError("Day 2 YouTube API upload is not enabled")
    if package.get("automatic_publication_enabled") is not False:
        raise RuntimeError("Automatic YouTube publication must remain disabled")
    if package.get("upload_policy") != PRIVATE_POLICY:
        raise RuntimeError("Day 2 private-upload policy is invalid")
    if package.get("upload_ready") is not True:
        raise RuntimeError("Day 2 YouTube upload requires the exact selected render mode")

    metadata = package.get("metadata")
    video = package.get("video")
    if not isinstance(metadata, dict) or not isinstance(video, dict):
        raise RuntimeError("Day 2 YouTube package is incomplete")
    if metadata.get("recommended_visibility") != "Private":
        raise RuntimeError("Day 2 visibility must be Private")
    if metadata.get("day") != 2:
        raise RuntimeError("Day 2 metadata identity is invalid")

    video_path = Path(str(video.get("file") or "")).resolve()
    expected_parent = (output_root / "MP4").resolve()
    if video_path.parent != expected_parent:
        raise RuntimeError("Day 2 package points outside the isolated MP4 directory")
    required_file(video_path, "Day 2 private-review MP4")
    from .release_contract import verify_current_scene_package
    gameweek = verify_current_scene_package(output_root)["gameweek"]
    quality, edition_key = render_identity(output_root, gameweek)
    if (quality != package.get("quality") or edition_key != package.get("edition_key")
            or metadata.get("title", "").startswith("[DRAFT] ") != (quality == "draft")):
        raise RuntimeError("Day 2 upload package and actual render mode do not match")

    from .shared import SPECS
    verify_delivery(video_path, SPECS[quality])

    upload_tags = [str(tag).strip() for tag in metadata.get("tags") or []]
    if upload_tags.count(edition_key) != 1:
        raise RuntimeError("Day 2 upload package is missing its edition tag")
    run_tag = manual_run_tag()
    if package.get("run_tag") != run_tag or (run_tag and upload_tags.count(run_tag) != 1):
        raise RuntimeError("Day 2 package does not belong to this GitHub run")
    if sum(len(tag) for tag in upload_tags) + max(0, len(upload_tags) - 1) > 500:
        raise RuntimeError("YouTube tags exceed the 500-character limit")

    return {
        "package_path": package_path,
        "video_path": video_path,
        "metadata": metadata,
        "upload_tags": upload_tags,
        "edition_key": edition_key,
        "run_tag": run_tag,
        "quality": quality,
    }


def _youtube_service():
    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "YouTube upload dependencies are missing; install google-api-python-client "
            "and google-auth"
        ) from exc

    credentials = Credentials(
        token=None,
        refresh_token=_required_env("YOUTUBE_OAUTH_REFRESH_TOKEN"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=_required_env("YOUTUBE_OAUTH_CLIENT_ID"),
        client_secret=_required_env("YOUTUBE_OAUTH_CLIENT_SECRET"),
        scopes=[YOUTUBE_UPLOAD_SCOPE, YOUTUBE_READ_SCOPE],
    )
    credentials.refresh(GoogleRequest())
    granted_scopes = set(credentials.granted_scopes or ())
    if granted_scopes:
        required = {YOUTUBE_UPLOAD_SCOPE, YOUTUBE_READ_SCOPE}
        missing = required - granted_scopes
        if missing:
            raise RuntimeError(
                "YouTube refresh token is missing required OAuth scope(s): "
                + ", ".join(sorted(missing))
            )
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def _verify_channel(youtube) -> dict[str, str]:
    expected_channel_id = _required_env("YOUTUBE_CHANNEL_ID")
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", expected_channel_id):
        raise RuntimeError("YOUTUBE_CHANNEL_ID has an invalid format")

    response = youtube.channels().list(
        part="id,snippet,contentDetails",
        mine=True,
        fields="items(id,snippet/title,contentDetails/relatedPlaylists/uploads)",
    ).execute(num_retries=5)
    items = response.get("items") or []
    if len(items) != 1:
        raise RuntimeError(
            f"Expected OAuth to resolve exactly one YouTube channel; found {len(items)}"
        )
    item = items[0]
    channel_id = str(item.get("id") or "")
    if channel_id != expected_channel_id:
        raise RuntimeError(
            "YouTube OAuth channel mismatch; refusing Day 2 upload. "
            f"expected={expected_channel_id}, authenticated={channel_id}"
        )
    return {
        "id": channel_id,
        "title": str(item.get("snippet", {}).get("title") or ""),
        "uploads": item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""),
    }


def _find_existing(youtube, channel, package):
    # Query the authenticated uploads playlist, not public search (which omits private videos).
    if not channel["uploads"]:
        raise RuntimeError("Cannot reconcile Day 2 upload history")
    cursor = None
    seen = set()
    matches = []
    expected = package["metadata"]["title"]
    run_tag = package.get("run_tag")
    for _ in range(100):  # 5,000 uploads, same cap as Day 1
        page = youtube.playlistItems().list(
            part="contentDetails", playlistId=channel["uploads"], maxResults=50,
            pageToken=cursor, fields="nextPageToken,items(contentDetails/videoId)",
        ).execute(num_retries=3)
        ids = [item["contentDetails"]["videoId"] for item in page.get("items", [])]
        if ids:
            response = youtube.videos().list(
                part="snippet,status", id=",".join(ids),
                fields="items(id,snippet(title,tags),status/privacyStatus)",
            ).execute(num_retries=3)
            for video in response.get("items", []):
                snippet = video["snippet"]
                tags = snippet.get("tags") or []
                # A separate manual dispatch must upload its own video, even for the
                # same GW and date. Only the exact run marker can reconcile a retry.
                if run_tag:
                    match = run_tag in tags
                else:
                    match = package["edition_key"] in tags or snippet.get("title") == expected
                if match:
                    matches.append(video["id"])
        cursor = page.get("nextPageToken")
        if not cursor:
            break
        if cursor in seen:
            raise RuntimeError("Invalid YouTube uploads pagination")
        seen.add(cursor)
    else:
        raise RuntimeError("Day 2 upload history exceeds the safe reconciliation limit")
    if len(matches) > 1:
        raise RuntimeError("Multiple matching Day 2 videos; refusing another upload")
    return matches[0] if matches else None


def _insert_private_video(youtube, package: dict[str, Any]) -> str:
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError("google-api-python-client is required for YouTube upload") from exc

    metadata = package["metadata"]
    body = {
        "snippet": {
            "title": metadata["title"],
            "description": metadata["description"],
            "tags": package["upload_tags"],
            "categoryId": metadata["category_id"],
            "defaultLanguage": metadata["language"],
        },
        "status": {
            "privacyStatus": YOUTUBE_PRIVACY_STATUS,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(
        str(package["video_path"]),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=False,
    )
    response = None
    while response is None:
        progress, response = request.next_chunk(num_retries=5)
        if progress is not None:
            print(
                f"[DAY 2 YOUTUBE] Private upload progress: "
                f"{progress.progress() * 100:.1f}%"
            )
    video_id = str((response or {}).get("id") or "")
    if not video_id:
        raise RuntimeError("Day 2 YouTube upload completed without a video ID")
    return video_id


def _confirm_private(youtube, video_id: str, *, channel_id: str | None = None, run_tag: str | None = None, expected_title: str | None = None) -> None:
    # Only retry a missing readback after a known video ID. Never retry the insert here.
    for delay in (2, 4, 8, None):
        response = youtube.videos().list(
            part="snippet,status",
            id=video_id,
            fields="items(id,snippet(channelId,title,tags),status(privacyStatus,uploadStatus))",
        ).execute(num_retries=5)
        items = response.get("items") or []
        # The video can be visible before its tags propagate. Retry only
        # incomplete metadata for the same private upload, never another insert.
        pending = not items
        if len(items) == 1 and run_tag:
            candidate = items[0]
            metadata = candidate.get("snippet") or {}
            state = candidate.get("status") or {}
            pending = (
                candidate.get("id") == video_id
                and (not channel_id or metadata.get("channelId") == channel_id)
                and (not expected_title or metadata.get("title") == expected_title)
                and state.get("privacyStatus") == YOUTUBE_PRIVACY_STATUS
                and state.get("uploadStatus") in ("uploaded", "processed")
                and not metadata.get("tags")
            )
        if not pending or delay is None:
            break
        time.sleep(delay)
    if len(items) != 1:
        raise RuntimeError("Could not verify the uploaded Day 2 YouTube video")
    item = items[0]
    status = item.get("status") or {}
    snippet = item.get("snippet") or {}
    if item.get("id") != video_id:
        raise RuntimeError("YouTube returned the wrong video identity")
    if channel_id and snippet.get("channelId") != channel_id:
        raise RuntimeError("YouTube returned a video from a different channel")
    if run_tag and run_tag not in (snippet.get("tags") or []):
        raise RuntimeError("YouTube video does not belong to this Day 2 run")
    if expected_title and snippet.get("title") != expected_title:
        raise RuntimeError("YouTube video title does not match the generated package")
    if status.get("uploadStatus") not in ("uploaded", "processed"):
        raise RuntimeError("YouTube video is not in an accepted upload state")
    actual = str(status.get("privacyStatus") or "")
    if actual != YOUTUBE_PRIVACY_STATUS:
        raise RuntimeError(
            f"YouTube safety check failed: expected private, received {actual!r}"
        )


_UPLOAD_STAGES = frozenset(("package", "oauth", "channel", "reconcile", "insert", "verify", "receipt"))
_API_REASONS = frozenset((
    "authError", "forbidden", "insufficientPermissions", "quotaExceeded",
    "dailyLimitExceeded", "uploadLimitExceeded", "invalidTitle", "invalidTags",
    "invalidDescription", "invalidCategoryId", "invalidPart", "videoNotFound",
    "playlistNotFound", "youtubeSignupRequired", "backendError",
    "rateLimitExceeded", "userRateLimitExceeded", "uploadRateLimitExceeded",
))


# Our own static messages -> public codes. Values from the message are never echoed.
_LOCAL_REASONS = (
    ("Missing required GitHub secret", "missing_secret"),
    ("missing required OAuth scope", "missing_scope"),
    ("YOUTUBE_CHANNEL_ID has an invalid format", "bad_channel_id"),
    ("channel mismatch", "wrong_channel"),
    ("exactly one YouTube channel", "channel_count"),
    ("Cannot reconcile Day 2 upload history", "no_uploads_playlist"),
    ("safe reconciliation limit", "history_limit"),
    ("Multiple matching Day 2 videos", "duplicate_videos"),
    ("Retry could not reconcile", "rerun_blocked_use_run_workflow"),
    ("without a video ID", "no_video_id"),
    ("Could not verify the uploaded", "readback_missing"),
    ("not in an accepted upload state", "upload_rejected_or_failed"),
    ("expected private", "not_private"),
    ("title does not match", "title_mismatch"),
)


def _safe_upload_failure(stage: str, error: Exception) -> str:
    """Public job summaries may contain static labels and allowlisted API codes only."""
    message = "Day 2 private delivery stopped: " + (stage if stage in _UPLOAD_STAGES else "unknown")
    status = getattr(getattr(error, "resp", None), "status", None)
    if type(status) is int and 400 <= status <= 599:
        message += f" (HTTP {status})"
        try:
            errors = json.loads(error.content).get("error", {}).get("errors", [])
            reason = errors[0].get("reason") if errors else None
        except (ValueError, AttributeError, TypeError, IndexError, KeyError):
            reason = None
        if isinstance(reason, str) and reason in _API_REASONS:
            message += f" [{reason}]"
    else:
        name = type(error).__name__
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", name):
            message += f" ({name})"
        for code in ("invalid_grant", "invalid_client", "invalid_scope", "unauthorized_client"):
            if code in str(error):
                message += f" [{code}]"
                break
        else:
            for text, code in _LOCAL_REASONS:
                if text in str(error):
                    message += f" [{code}]"
                    break
    return message


def _summarize_upload_failure(stage: str, error: Exception) -> None:
    public = os.environ.get("DAY2_PUBLIC_ERROR_FILE")
    if public:
        try:
            Path(public).write_text(_safe_upload_failure(stage, error) + "\n", encoding="utf-8")
        except OSError:
            pass  # Never mask the original upload failure.
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write("### Day 2 YouTube delivery\n- " + _safe_upload_failure(stage, error) + "\n")
        except OSError:
            pass  # Never mask the original upload failure.


def upload_private(output_root: Path) -> dict[str, Any]:
    output_root = output_root.resolve()
    try:
        package = _validate_package(output_root)
    except Exception as exc:
        _summarize_upload_failure("package", exc)
        raise
    report_path = output_root / "Data" / REPORT_NAME
    report: dict[str, Any] = {
        "version": "FPL-VORTEX-DAY2-YOUTUBE-PRIVATE-UPLOAD-V1",
        "started_at": utc_now(),
        "status": "starting",
        "package_file": str(package["package_path"]),
        "safety": dict(PRIVATE_POLICY),
    }
    write_json_atomic(report_path, report)

    stage = "oauth"
    try:
        youtube = _youtube_service()
        stage = "channel"
        channel = _verify_channel(youtube)
        report["channel"] = {"id": channel["id"], "title": channel["title"]}
        report["status"] = "channel_verified"
        write_json_atomic(report_path, report)

        stage = "reconcile"
        existing_id = _find_existing(youtube, channel, package)
        if existing_id is None and int(os.environ.get("GITHUB_RUN_ATTEMPT", "1")) > 1:
            raise RuntimeError("Retry could not reconcile the previous upload; refusing a blind insert")
        stage = "insert"
        video_id = existing_id or _insert_private_video(youtube, package)
        stage = "receipt"
        report.update(
            {
                "status": "private_video_uploaded_verification_pending",
                "youtube": {
                    "video_id": video_id,
                    "privacy_status": YOUTUBE_PRIVACY_STATUS,
                    "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
                },
            }
        )
        write_json_atomic(report_path, report)

        stage = "verify"
        _confirm_private(
            youtube, video_id,
            channel_id=channel["id"],
            run_tag=package.get("run_tag"),
            expected_title=package.get("metadata", {}).get("title") if package.get("run_tag") else None,
        )
        stage = "receipt"
        report["status"] = "private_upload_complete"
        report["completed_at"] = utc_now()
        report["fresh_upload"] = existing_id is None
        report["run_tag"] = package.get("run_tag")
        write_json_atomic(report_path, report)

        print("[DAY 2 YOUTUBE] PRIVATE upload: PASS")
        print(f"[DAY 2 YOUTUBE] Studio: {report['youtube']['studio_url']}")
        print("[DAY 2 YOUTUBE] Public/Unlisted/scheduled publishing: DISABLED")
        return report
    except Exception as exc:
        _summarize_upload_failure(stage, exc)
        report["status"] = "failed"
        report["failed_at"] = utc_now()
        report["error"] = f"{type(exc).__name__}: {exc}"
        write_json_atomic(report_path, report)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build or upload the isolated Day 2 private YouTube package"
    )
    parser.add_argument(
        "command",
        choices=("build", "upload"),
        help="build validates metadata; upload performs a Private-only upload",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(os.environ.get("DAY2_OUTPUT_ROOT", DEFAULT_OUTPUT_ROOT)),
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--video-date", default="")
    args = parser.parse_args()

    if args.command == "build":
        build_package(
            args.output_root,
            args.config,
            args.video_date.strip() or None,
        )
    else:
        upload_private(args.output_root)


if __name__ == "__main__":
    main()
