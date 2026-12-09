import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from vortex.day1_broadcast import SCENES
from vortex.day1_market_opening import episode_title
from vortex.day1_notebook_runtime import patch_day1_render_mode, patch_market_opening
from vortex.day1_render_mode import FINAL, DRAFT, render_mode, video_title
from vortex.youtube_private_upload import _validate_package, upload_day1_package
from vortex.youtube_studio_package import build_youtube_studio_package


class Day1Modes(TestCase):
    def test_render_modes_do_not_silently_accept_bad_input(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(render_mode(), FINAL)
        with patch.dict(os.environ, {"VORTEX_DAY1_RENDER_MODE": "draft"}):
            self.assertEqual(render_mode(), DRAFT)
            DRAFT.verify(854, 480, 10)
            with self.assertRaises(ValueError):
                DRAFT.verify(3840, 2160, 30)
        with patch.dict(os.environ, {"VORTEX_DAY1_RENDER_MODE": "unknown"}):
            with self.assertRaises(ValueError):
                render_mode()

    def test_hosted_notebook_chooses_resolution_before_capture(self):
        repo = Path(__file__).resolve().parents[1]
        source = patch_day1_render_mode(patch_market_opening((repo / "1_final_day1.py").read_text()))
        compile(source, "draft runtime", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        self.assertIn('MP4_QUALITY = _day1_render_mode().name.upper()', source)
        self.assertIn('device_scale_factor=H / DESIGN_H if MP4_QUALITY == "DRAFT" else 1', source)
        self.assertIn('VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS = 3840, 2160, 24', source)
        uploader = (repo / "vortex/day1_value_render.py").read_text()
        self.assertIn('f"--fps={mode.fps}"', uploader)

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg required")
    def test_real_draft_video_package_and_private_preflight(self):
        with TemporaryDirectory() as temp, patch.dict(os.environ, {
            "VORTEX_DAY1_RENDER_MODE": "draft", "GITHUB_SHA": "a" * 40
        }, clear=True):
            root = Path(temp)
            for name in ("MP4", "DATA", "SLIDE"):
                (root / name).mkdir()
            video = root / "MP4/GW15_COMBINED.mp4"
            segments = []
            args = ["ffmpeg", "-v", "error", "-y"]
            for i, color in enumerate(("0xffffff", "0x444444", "0x888888", "0xbbbbbb")):
                args += ["-f", "lavfi", "-i", f"color=c={color}:s=854x480:r=10:d=10"]
                segments.append(f"[{i}:v]")
            subprocess.run([*args, "-f", "lavfi", "-i", "anullsrc=r=48000",
                            "-filter_complex", "".join(segments)+"concat=n=4:v=1:a=0[v]",
                            "-map", "[v]", "-map", "4:a", "-t", "40", "-c:v", "libx264",
                            "-preset", "ultrafast", "-threads", "2", "-c:a", "aac", str(video)], check=True)
            def write(name, value):
                (root / "DATA" / f"{name}.json").write_text(json.dumps(value))
            write("final_video_qa", {"passed": True, "render_mode": "draft",
                 "video_output": [854,480], "scene_keys": list(SCENES),
                 "sections": [{"key": k, "duration": 10} for k in SCENES],
                 "external_media_integration": {"applied": True,
                     "final_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}})
            write("gw_review_package", {"gw": 14, "status": "FINAL"})
            write("scene05_value_board", {"nextGameweek": 15})
            write("market_opening", {"gameweek": 15, "player": "Test Player", "title": episode_title("Test Player")})
            build_youtube_studio_package(root)
            result = _validate_package(root)
            self.assertEqual(result["render_mode"], "draft")
            self.assertEqual(result["metadata"]["title"], video_title(episode_title("Test Player"), "draft"))
            self.assertNotIn("fpl-vortex-auto-gw15-video-1-of-3", result["upload_tags"])
            with patch.dict(os.environ, {"VORTEX_DAY1_RENDER_MODE": "final"}):
                with self.assertRaisesRegex(RuntimeError, "requested Day 1 run"):
                    _validate_package(root)

    def test_draft_and_final_have_separate_private_upload_identity(self):
        with (
            TemporaryDirectory() as temp,
            patch.dict(os.environ, {}, clear=True),
            patch("vortex.youtube_private_upload._official_season_identity",
                  return_value=("2026-2027", datetime(2026, 7, 1, tzinfo=timezone.utc))),
            patch("vortex.youtube_private_upload._youtube_service"),
            patch("vortex.youtube_private_upload._verify_channel", return_value={"id": "id", "title": "title"}),
            patch("vortex.youtube_private_upload._find_existing_gameweek_video",
                  return_value={"video_id": "existing-id", "privacy_status": "private"}) as lookup,
            patch("vortex.youtube_private_upload._confirm_private"),
            patch("vortex.youtube_private_upload._insert_private_video") as upload,
        ):
            target = Path(temp) / "receipt.json"
            seen = {}
            for mode in ("draft", "final"):
                package = {"package_path": target, "metadata": {"preview_gw": 15, "review_gw": 14},
                           "upload_tags": ["FPL"], "render_revision": "a"*40, "render_mode": mode}
                report = upload_day1_package(package, target)
                self.assertEqual(report["safety"]["requested_privacy_status"], "private")
                self.assertFalse(report["safety"]["notify_subscribers"])
                seen[mode] = lookup.call_args.kwargs
            self.assertNotEqual(seen["draft"]["marker"], seen["final"]["marker"])
            self.assertEqual(seen["draft"]["legacy_marker"], seen["draft"]["marker"])
            self.assertNotEqual(seen["draft"]["revision_tag"], seen["final"]["revision_tag"])
            upload.assert_not_called()
