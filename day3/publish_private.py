from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

# Actions launches this file directly, which puts day3/ on the import path.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vortex.expert_editorial import source_credits


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _required_env(name: str) -> str:
    value = str(os.environ.get(name, "") or "").strip()
    if not value:
        raise RuntimeError(f"Missing required GitHub secret: {name}")
    return value


def _oauth_value(primary: str, fallback: str) -> str:
    value = str(os.environ.get(primary, "") or "").strip()
    return value or _required_env(fallback)


def _one_final_video(output_root: Path) -> Path:
    mp4_dir = output_root / "MP4"
    candidates = sorted(
        path
        for pattern in ("*COMBINED*.mp4", "*combined*.mp4")
        for path in mp4_dir.glob(pattern)
        if path.is_file() and path.stat().st_size > 0
    )
    unique: dict[Path, None] = {}
    for path in candidates:
        unique[path.resolve()] = None
    candidates = sorted(unique)

    if len(candidates) != 1:
        all_mp4 = sorted(path.name for path in mp4_dir.glob("*.mp4") if path.is_file())
        raise RuntimeError(
            "Expected exactly one complete final MP4. "
            f"Matched {len(candidates)} candidates: {[p.name for p in candidates]}. "
            f"All MP4 files: {all_mp4}"
        )
    return candidates[0]


def _probe_video(video_path: Path) -> dict[str, Any]:
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,codec_name,avg_frame_rate,pix_fmt,color_space,color_transfer,color_primaries,sample_rate,bit_rate",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(completed.stdout)
    streams = payload.get("streams") or []
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "codec": video.get("codec_name"),
        "fps": video.get("avg_frame_rate"),
        "pixel_format": video.get("pix_fmt"),
        "color": [video.get(field) for field in ("color_space", "color_transfer", "color_primaries")],
        "audio_codec": audio.get("codec_name"),
        "audio_sample_rate": int(audio.get("sample_rate") or 0),
        "audio_bit_rate": int(audio.get("bit_rate") or 0),
        "duration": float((payload.get("format") or {}).get("duration") or 0.0),
    }


def validate_master(video_path: Path, *, short: bool = False, max_duration: float | None = None) -> dict[str, Any]:
    probe = _probe_video(video_path)
    expected = {
        "width": 3840, "height": 2160, "codec": "h264", "fps": "60/1",
        "pixel_format": "yuv420p", "color": ["bt709"] * 3, "audio_codec": "aac",
        "audio_sample_rate": 48000,
    }
    if short:
        expected.update(width=2160, height=3840)
    failures = [key for key, value in expected.items() if probe[key] != value]
    if (not math.isfinite(probe["duration"]) or probe["duration"] <= 0 or (short and probe["duration"] > 60)
            or (max_duration is not None and probe["duration"] > max_duration)):
        failures.append("duration")
    if probe["audio_bit_rate"] < 192_000:
        failures.append("AAC bitrate below 192 kb/s")
    if failures:
        raise RuntimeError("Day 3 master media contract failed: " + ", ".join(failures))
    print("Verified Day 3 master: " + json.dumps(probe, sort_keys=True))
    return probe


def _infer_gameweeks(output_root: Path, final_video: Path) -> tuple[int, int | None]:
    for text in (final_video.name, str(final_video)):
        match = re.search(r"GW[_ -]?(\d{1,2})(?=[^0-9]|$)", text, flags=re.IGNORECASE)
        if match:
            preview_gw = int(match.group(1))
            if 1 <= preview_gw <= 38:
                return preview_gw, preview_gw - 1 if preview_gw > 1 else None

    review_path = output_root / "DATA" / "gw_review_package.json"
    if review_path.is_file():
        try:
            review = json.loads(review_path.read_text(encoding="utf-8"))
            review_gw = int(review.get("gw") or 0)
            if 1 <= review_gw <= 37:
                return review_gw + 1, review_gw
        except Exception:
            pass

    raise RuntimeError("Could not infer the planning Gameweek from final Day 3 output.")


def _thumbnail_source(output_root: Path, plan: str) -> Path:
    slide_dir = output_root / "SLIDE"
    final_thoughts = slide_dir / "final_thoughts_00.png"
    if final_thoughts.is_file():
        return final_thoughts
    preferred_names = {
        "ROLL": (
            "my_plan_5a_roll_scene_4k.png",
            "transfer_decision_desk_scene_4k.png",
        ),
        "TRANSFER": (
            "my_plan_5b_transfer_scene_4k.png",
            "transfer_decision_desk_scene_4k.png",
        ),
        "NEITHER": (
            "transfer_decision_desk_scene_4k.png",
            "projected_goals_scene_4k.png",
        ),
    }
    for name in preferred_names.get(plan, preferred_names["NEITHER"]):
        candidate = slide_dir / name
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    generic = sorted(
        path for path in slide_dir.glob("*.png")
        if path.is_file() and path.stat().st_size > 0
        and not path.name.startswith("final_shortlists")
    )
    if not generic:
        raise FileNotFoundError("No rendered Day 3 slide is available for the YouTube thumbnail.")
    return generic[0]


def _build_thumbnail(output_root: Path, plan: str) -> Path:
    source = _thumbnail_source(output_root, plan)
    destination = output_root / "DATA" / "youtube_thumbnail.jpg"
    destination.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source) as image:
        image = image.convert("RGB")
        fitted = ImageOps.fit(
            image,
            (1280, 720),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        fitted.save(destination, format="JPEG", quality=94, optimize=True, progressive=True)

    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RuntimeError("Thumbnail generation failed.")
    if destination.stat().st_size > 50 * 1024 * 1024:
        raise RuntimeError("Generated thumbnail exceeds YouTube's 50 MB limit.")

    print(f"✅ Matching thumbnail source: {source}")
    print(f"✅ YouTube thumbnail: {destination}")
    return destination


def _availability_hook(snapshot: dict[str, Any], preview_gw: int) -> str | None:
    if snapshot.get("next_gw") != preview_gw:
        return None
    scope = snapshot.get("video_scope", {})
    players = snapshot.get("players", {})
    for player_id in sorted(set(scope.get("decision_player_ids", ())) &
                            set(scope.get("quoted_news_player_ids", ()))):
        player = players.get(str(player_id), {})
        if player.get("availability") != 0 or player.get("availability_reason") not in {
            "INJURED", "SUSPENDED", "UNAVAILABLE",
        }:
            continue
        name = " ".join(str(player.get("name") or "").split())
        if name and name.isprintable() and not set(name) & {"<", ">"}:
            return f"{name} Ruled Out"
    return None


def _metadata(preview_gw: int, review_gw: int | None, plan: str, transfer_mode: str,
              *, snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    plan_text = {
        "NEITHER": "Final Analysis",
        "ROLL": "Roll Transfer Plan",
        "TRANSFER": "Transfer Plan",
    }.get(plan, "Final Analysis")
    transfer_note = ""
    if plan == "TRANSFER":
        transfer_note = f" • {transfer_mode.title()} transfer selection"

    hook = {
        "ROLL": "Roll the Transfer?",
        "TRANSFER": "Which Transfer Makes the XI?",
        "NEITHER": "Who Starts and Who Sits?",
    }.get(plan, "Who's Worth Starting?")
    title = f"{hook} FPL GW{preview_gw} Final Thoughts"
    news_hook = _availability_hook(snapshot or {}, preview_gw)
    if news_hook:
        candidate = f"{news_hook} | FPL GW{preview_gw} Final Thoughts"
        if len(candidate) <= 70:
            title = candidate
    if len(title) > 70:
        raise RuntimeError("Generated YouTube title exceeds 70 characters.")

    review_line = (
        f"Includes the GW{review_gw} review and the complete GW{preview_gw} decision process."
        if review_gw
        else f"Complete GW{preview_gw} decision process."
    )
    description = "\n".join(
        [
            f"FPL VORTEX Gameweek {preview_gw} final decision video.",
            review_line,
            "",
            f"Plan mode: {plan_text}{transfer_note}",
            "",
            "Covered in this video:",
            "• Projected goals and clean-sheet outlook",
            "• Defensive contribution (DEFCON)",
            "• Transfer Decision Desk",
            "• Gameweek review and elite ownership trends",
            "• Final benching and captaincy decisions",
            "",
            "Model-led FPL analysis using current public data. Projections are not guarantees.",
            "",
            f"#FPL #FantasyPremierLeague #FPLGW{preview_gw} #FPLVORTEX",
        ]
    )
    description += source_credits(preview_gw)
    tags = [
        "FPL",
        "Fantasy Premier League",
        f"FPL GW{preview_gw}",
        f"Gameweek {preview_gw}",
        "FPL transfers",
        "FPL captain",
        "FPL bench",
        "FPL tips",
        "FPL VORTEX",
    ]
    return {
        "title": title,
        "description": description,
        "tags": tags,
        "category_id": "17",
        "language": "en-GB",
    }


def _youtube_service():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials(
        token=None,
        refresh_token=_required_env("YOUTUBE_OAUTH_REFRESH_TOKEN"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=_oauth_value("YOUTUBE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_ID"),
        client_secret=_oauth_value(
            "YOUTUBE_OAUTH_CLIENT_SECRET",
            "GOOGLE_OAUTH_CLIENT_SECRET",
        ),
        scopes=[YOUTUBE_UPLOAD_SCOPE, YOUTUBE_READ_SCOPE],
    )
    try:
        credentials.refresh(GoogleRequest())
    except RefreshError as error:
        if any(isinstance(arg, dict) and arg.get("error") == "invalid_grant" for arg in error.args):
            raise RuntimeError(
                "YouTube refresh token expired or revoked. Reauthorize the channel and "
                "replace YOUTUBE_OAUTH_REFRESH_TOKEN."
            ) from None
        raise RuntimeError("YouTube OAuth refresh could not be verified.") from None
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def _verify_channel(youtube) -> dict[str, str]:
    expected_channel_id = _required_env("YOUTUBE_CHANNEL_ID")
    response = youtube.channels().list(
        part="id,snippet,contentDetails",
        mine=True,
        fields="items(id,snippet/title,contentDetails/relatedPlaylists/uploads)",
    ).execute(num_retries=5)
    items = response.get("items") or []
    if len(items) != 1:
        raise RuntimeError(f"Expected exactly one authenticated YouTube channel; found {len(items)}.")
    actual_id = str(items[0].get("id") or "")
    if actual_id != expected_channel_id:
        raise RuntimeError(
            "YouTube OAuth channel mismatch; refusing upload. "
            f"expected={expected_channel_id}, authenticated={actual_id}"
        )
    return {
        "id": actual_id,
        "uploads": str(items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or ""),
        "title": str((items[0].get("snippet") or {}).get("title") or ""),
    }


def _upload_video(youtube, video_path: Path, metadata: dict[str, Any]) -> str:
    from googleapiclient.http import MediaFileUpload

    request = youtube.videos().insert(
        part="snippet,status",
        notifySubscribers=False,
        body={
            "snippet": {
                "title": metadata["title"],
                "description": metadata["description"],
                "tags": metadata["tags"],
                "categoryId": metadata["category_id"],
                "defaultLanguage": metadata["language"],
            },
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": False,
            },
        },
        media_body=MediaFileUpload(
            str(video_path),
            mimetype="video/mp4",
            chunksize=8 * 1024 * 1024,
            resumable=True,
        ),
    )

    response = None
    while response is None:
        progress, response = request.next_chunk(num_retries=5)
        if progress is not None:
            print(f"📤 YouTube upload: {progress.progress() * 100:.1f}%")

    video_id = str((response or {}).get("id") or "")
    if not video_id:
        raise RuntimeError("YouTube upload completed without a video ID.")
    return video_id


def _set_thumbnail(youtube, video_id: str, thumbnail_path: Path) -> None:
    from googleapiclient.http import MediaFileUpload

    response = youtube.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(
            str(thumbnail_path),
            mimetype="image/jpeg",
            resumable=False,
        ),
    ).execute(num_retries=5)
    items = response.get("items") or []
    if not items:
        raise RuntimeError("YouTube did not confirm the custom thumbnail.")
    print("✅ Matching custom thumbnail applied to private YouTube upload.")


def _verify_private(youtube, video_id: str) -> None:
    response = youtube.videos().list(
        part="status",
        id=video_id,
        fields="items(id,status/privacyStatus)",
    ).execute(num_retries=5)
    items = response.get("items") or []
    if len(items) != 1:
        raise RuntimeError("Could not verify uploaded YouTube video.")
    privacy = str((items[0].get("status") or {}).get("privacyStatus") or "")
    if privacy != "private":
        raise RuntimeError(f"Upload safety check failed: privacyStatus={privacy!r}")


def prepare_delivery(output_root: Path, plan: str, transfer_mode: str):
    final_video = _one_final_video(output_root)
    final_thoughts = "FINAL_THOUGHTS" in final_video.name
    probe = validate_master(final_video, max_duration=720 if final_thoughts else None)
    preview_gw, review_gw = _infer_gameweeks(output_root, final_video)
    thumbnail_path = _build_thumbnail(output_root, plan)
    data = output_root / "DATA"
    snapshot = json.loads((data / "day3_live_evidence.json").read_text(encoding="utf-8"))
    metadata = _metadata(preview_gw, review_gw, plan, transfer_mode, snapshot=snapshot)
    evidence = json.loads((data / "day3_script_evidence.json").read_text(encoding="utf-8"))
    if final_thoughts:
        metadata["title"] = f"FPL GW{preview_gw} Final Thoughts"
        metadata["description"] = (
            f"My FPL Gameweek {preview_gw} final decisions. Team news, transfers, captaincy, "
            "bench order and my final team. Projected points are estimates."
            + source_credits(preview_gw)
        )
    elapsed = 0.0
    chapters = []
    for entry in evidence["delivery_timeline"]:
        if entry["kind"] != "transition":
            seconds = int(elapsed)
            chapters.append(f"{seconds // 60:02d}:{seconds % 60:02d} {entry['label']}")
        elapsed += float(entry["duration"])
    metadata["description"] += "\n\nTimeline\n" + "\n".join(chapters)
    metadata["description"] += "\n\nOfficial FPL data https://fantasy.premierleague.com/\nOdds benchmark https://the-odds-api.com/"
    (data / "youtube_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    short = None
    if snapshot.get("short_claims"):
        short_path = output_root / "MP4" / f"Day3_GW{snapshot['next_gw']}_SHORT.mp4"
        short_thumbnail = data / "day3_short_thumbnail.jpg"
        if not short_thumbnail.is_file() or short_thumbnail.stat().st_size == 0:
            raise ValueError("Missing Day 3 Short thumbnail")
        short = (short_path, short_thumbnail, validate_master(short_path, short=True),
                 json.loads((data / "day3_short_metadata.json").read_text(encoding="utf-8")))
    return (final_video, thumbnail_path, probe, metadata), short, snapshot


def _find_episode(youtube, playlist: str, tag: str, media_tag: str) -> str | None:
    if not playlist:
        raise RuntimeError("YouTube verification requires access to the channel uploads playlist")
    page = None
    while True:
        result = youtube.playlistItems().list(
            part="contentDetails", playlistId=playlist, maxResults=50, pageToken=page,
            fields="nextPageToken,items(contentDetails/videoId)",
        ).execute(num_retries=5)
        ids = [item["contentDetails"]["videoId"] for item in result.get("items", [])]
        if ids:
            videos = youtube.videos().list(
                part="snippet", id=",".join(ids), fields="items(id,snippet/tags)",
            ).execute(num_retries=5)
            matches = [item for item in videos.get("items", []) if tag in item["snippet"].get("tags", [])]
            if len(matches) > 1:
                raise RuntimeError("Multiple existing YouTube uploads have the Day 3 episode tag")
            if matches:
                if media_tag not in matches[0]["snippet"]["tags"]:
                    raise RuntimeError("A private Day 3 draft already exists for this plan with different media.")
                return matches[0]["id"]
        page = result.get("nextPageToken")
        if not page:
            return None


def publish(output_root: Path, plan: str, transfer_mode: str) -> dict[str, Any]:
    from googleapiclient.errors import HttpError
    from day3.verify_evidence import file_hash, verify_bundle

    output_root = output_root.resolve()
    verify_bundle(output_root)
    main, short, snapshot = prepare_delivery(output_root, plan, transfer_mode)
    videos = {}
    if short:
        videos["short"] = short
    if not short or os.environ.get("DAY3_UPLOAD_MAIN", "true").lower() == "true":
        videos["main"] = main
    report_path = output_root / "DATA" / "youtube_private_upload.json"
    report: dict[str, Any] = {"privacy_status": "private", "plan": plan, "uploads": {}}
    try:
        with _youtube_service() as youtube:
            channel = _verify_channel(youtube)
            report["channel"] = channel
            for form, (video, thumbnail, probe, metadata) in videos.items():
                inputs = [snapshot["deadline"], plan, transfer_mode, form]
                if plan == "NEITHER":
                    inputs.append(os.environ.get("DAY3_PLANNED_CHIP", "Wildcard"))
                if plan == "TRANSFER" and transfer_mode == "MANUAL":
                    inputs.extend(os.environ.get(f"DAY3_{side}_{i}", "") for i in range(1, 6) for side in ("OUT", "IN"))
                tag = "fpl-vortex-day3-" + hashlib.sha256(json.dumps(inputs).encode()).hexdigest()[:24]
                media_tag = "fpl-vortex-media-" + file_hash(video)
                existing = _find_episode(youtube, channel["uploads"], tag, media_tag)
                metadata = {**metadata, "tags": [*metadata["tags"], tag, media_tag]}
                video_id = existing or _upload_video(youtube, video, metadata)
                _verify_private(youtube, video_id)
                if form == "main":
                    _set_thumbnail(youtube, video_id, thumbnail)
                report["uploads"][form] = {"video_id": video_id, "reused": bool(existing),
                                           "video_probe": probe, "thumbnail_file": thumbnail.name}
                pending = report_path.with_suffix(".tmp")
                pending.write_text(json.dumps(report, indent=2), encoding="utf-8")
                pending.replace(report_path)
    except HttpError as error:
        try:
            reasons = {item.get("reason") for item in json.loads(error.content)["error"]["errors"]}
        except (ValueError, KeyError, TypeError, AttributeError):
            reasons = set()
        if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
            raise RuntimeError("YouTube quota exceeded. Retry after quota resets.") from None
        raise RuntimeError(f"YouTube API request failed (HTTP {error.resp.status}).") from None

    print(f"Verified {len(report['uploads'])} private Day 3 draft(s).")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload the final Day 3 MP4 as a private YouTube draft with its matching thumbnail.")
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--plan", required=True, choices=["NEITHER", "ROLL", "TRANSFER"])
    parser.add_argument("--transfer-mode", required=True, choices=["AUTO", "MANUAL"])
    parser.add_argument("--prepare-only", action="store_true", help="Validate media and write metadata and thumbnail locally.")
    args = parser.parse_args()
    if args.prepare_only:
        prepare_delivery(args.output_root.resolve(), args.plan, args.transfer_mode)
    else:
        publish(args.output_root, args.plan, args.transfer_mode)


if __name__ == "__main__":
    main()
