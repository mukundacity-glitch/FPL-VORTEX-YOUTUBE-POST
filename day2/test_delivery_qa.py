import json
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from day2.delivery_qa import verify_streams, verify_delivery
from day2.shared import SPECS


def fixture(mode="final", rate=None):
    width, height, fps = SPECS[mode]
    rate = Fraction(rate or fps)
    pts = [{"pts": round(i * 90000 / rate)} for i in range(fps * 10)]
    streams = [
        {"codec_type": "video", "codec_name": "h264", "width": width,
         "height": height, "r_frame_rate": str(rate), "avg_frame_rate": str(rate),
         "time_base": "1/90000", "nb_frames": str(len(pts))},
        {"codec_type": "audio", "codec_name": "aac"},
    ]
    return streams, pts


class DeliveryRateTests(unittest.TestCase):
    def test_exact_failed_production_average(self):
        streams, pts = fixture()
        streams[0]["avg_frame_rate"] = "831150000/27709739"
        result = verify_streams(streams, SPECS["final"], pts)
        self.assertEqual(result["nominal_fps"], 30)
        self.assertAlmostEqual(result["average_fps"], 29.995, places=3)

    def test_both_delivery_profiles(self):
        for mode in SPECS:
            with self.subTest(mode=mode):
                streams, pts = fixture(mode)
                self.assertEqual(verify_streams(streams, SPECS[mode], pts)["nominal_fps"], SPECS[mode][2])

    def test_guessed_rate_is_not_the_presentation_rate(self):
        streams, pts = fixture("draft")
        streams[0]["r_frame_rate"] = "50/1"
        for packet in pts[40:]:
            packet["pts"] += 1920
        self.assertEqual(verify_streams(streams, SPECS["draft"], pts)["cadence_discontinuities"], 1)

    def test_rounding_at_six_known_joins(self):
        streams, pts = fixture()
        for index in (40, 80, 120, 160, 200, 240):
            for packet in pts[index:]:
                packet["pts"] += 72  # 0.8 ms at a 90 kHz timescale
        self.assertEqual(verify_streams(streams, SPECS["final"], pts)["nominal_fps"], 30)

    def test_short_4k_container_average_tracks_real_join_padding(self):
        streams, pts = fixture()
        pts = [{"pts": i * 3000 + (7920 if i >= 64 else 0)} for i in range(784)]
        streams[0]["nb_frames"] = str(len(pts))
        streams[0]["avg_frame_rate"] = "294000/9833"
        result = verify_streams(streams, SPECS["final"], pts)
        self.assertEqual(result["cadence_discontinuities"], 1)
        self.assertEqual(result["nominal_fps"], 30)
        # A container may derive its average using decoding timestamps,
        # which can differ from presentation timestamps. Keep metadata
        # diagnostic, and reject actual timing faults instead.
        for p in pts[64:]:
            p["pts"] -= 7920
        self.assertEqual(verify_streams(streams, SPECS["final"], pts)["cadence_discontinuities"], 0)
        pts[64]["pts"] = pts[63]["pts"]
        with self.assertRaises(RuntimeError):
            verify_streams(streams, SPECS["final"], pts)

    def test_bad_rates_rejected(self):
        for rate in ("24", "30000/1001", "60"):
            streams, pts = fixture(rate=rate)
            with self.subTest(rate=rate), self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"], pts)
        for value in ("0/0", "0", "N/A", None):
            streams, pts = fixture()
            streams[0]["avg_frame_rate"] = value
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"], pts)

    def test_duplicate_or_excessive_discontinuities_rejected(self):
        streams, pts = fixture()
        pts[10]["pts"] = pts[9]["pts"]
        with self.assertRaises(RuntimeError):
            verify_streams(streams, SPECS["final"], pts)
        streams, pts = fixture()
        for index in range(20, 280, 30):
            for p in pts[index:]:
                p["pts"] += 600
        with self.assertRaises(RuntimeError):
            verify_streams(streams, SPECS["final"], pts)

    def test_resolution_codec_and_audio_remain_strict(self):
        for field, value in (("width", 1920), ("height", 1080), ("codec_name", "hevc")):
            streams, pts = fixture()
            streams[0][field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"], pts)
        streams, pts = fixture()
        for bad in (streams[:1], streams + [streams[1]],
                    [streams[0], {"codec_type": "audio", "codec_name": "mp3"}]):
            with self.assertRaises(RuntimeError):
                verify_streams(bad, SPECS["final"], pts)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
class RealConcatTests(unittest.TestCase):
    def test_real_mpegts_join_with_aac_padding(self):
        # Real H.264/AAC encode, MPEG-TS remux and concatenation, exactly
        # the media container path that triggered run #101. Non-aligned
        # audio duration produces a legitimate frame timestamp discontinuity.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def run(*args):
                subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)],
                               cwd=root, check=True, capture_output=True)
            for name, length in (("opening", "2.13"), ("program", "10.0")):
                run("-f", "lavfi", "-i", "color=c=navy:s=854x480:r=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", length, "-c:v", "libx264", "-preset", "ultrafast",
                    "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-ac", "2", name + ".mp4")
                run("-i", name + ".mp4", "-c", "copy", "-bsf:v",
                    "h264_mp4toannexb", "-f", "mpegts", name + ".ts")
            (root / "concat.txt").write_text("file 'opening.ts'\nfile 'program.ts'\n")
            run("-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy",
                "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", "final.mp4")
            receipt = verify_delivery(root / "final.mp4", SPECS["draft"])
            self.assertEqual(receipt["nominal_fps"], 10)
            self.assertGreater(receipt["packet_count"], 100)
            self.assertLessEqual(receipt["cadence_discontinuities"], 1)

            # Confirm that genuine A/V truncation is still blocked by the
            # same gate used in production and immediately before upload.
            run("-i", "final.mp4", "-map", "0:v:0", "-map", "0:a:0",
                "-c:v", "copy", "-af", "atrim=duration=2",
                "-c:a", "aac", "truncated-audio.mp4")
            with self.assertRaisesRegex(RuntimeError, "audio and video timelines"):
                verify_delivery(root / "truncated-audio.mp4", SPECS["draft"])



    def test_full_4k_media_pipeline(self):
        from unittest.mock import patch
        from day2.media import integrate_media, PROGRAM_NAME, FINAL_NAME

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "assets"
            for folder in (assets, root / "MP4", root / "MP3", root / "Data"):
                folder.mkdir()
            def run(*args):
                subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)],
                               check=True, capture_output=True)
            def video(path, size, duration, frequency):
                run("-f", "lavfi", "-i", f"color=c=navy:s={size}:r=30",
                    "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000",
                    "-t", duration, "-c:v", "libx264", "-preset", "ultrafast",
                    "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-ar", "48000", "-ac", "2", path)
            video(root / "MP4" / PROGRAM_NAME, "3840x2160", "24", 440)
            video(assets / "opening.mp4", "854x480", "2.13", 660)
            for name, frequency in (("Background_music.mp3", 220), ("outro.mp3", 330)):
                run("-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000",
                    "-t", "8", "-c:a", "libmp3lame", "-ac", "2", assets / name)
            with patch.dict("os.environ", {"DAY2_QUALITY": "final", "RUNNER_TEMP": str(root)}):
                report = integrate_media(root, assets)
            self.assertTrue(report["passed"])
            self.assertTrue(report["final"]["program_video_stream_copy"])
            self.assertEqual(report["opening"]["transition"], "first_program_frame_dissolve")
            self.assertEqual(report["opening"]["additional_intro_seconds"], 0.0)
            self.assertAlmostEqual(report["opening"]["transition_seconds"], 0.4)
            self.assertEqual(report["opening"]["source_resolution"], [854, 480])
            self.assertEqual(report["final"]["resolution"], [3840, 2160])
            self.assertEqual(report["final"]["fps"], 30)
            self.assertEqual(report["outro_music"]["excerpt_duration"], 6)
            self.assertLessEqual(report["final"]["loudness"]["true_peak_dbtp"], -1)
            self.assertAlmostEqual(report["program"]["narration_loudness"]["normalized_lufs"], -18, delta=.8)
            receipt = verify_delivery(root / "MP4" / FINAL_NAME, SPECS["final"])
            self.assertEqual(receipt["nominal_fps"], 30)
            self.assertGreater(receipt["packet_count"], 720)

            # Exercise the actual metadata builder and pre-upload revalidation
            # with synthetic scene identities; no YouTube credentials or API calls.
            from day2 import youtube
            (root / "Data" / "day2_edition.json").write_text(
                json.dumps({"season": "2026-27", "gameweek": 16}))
            context = {"gameweek": 16,
                       "expected_minutes_players": [{"name": "Test player"}],
                       "differential_players": [{"name": "Test differential"}]}
            with patch.dict("os.environ", {"DAY2_QUALITY": "final"}), \
                    patch("day2.release_contract.verify_current_scene_package", return_value=context), \
                    patch("day2.editorial.youtube_credits", return_value=""):
                package = youtube.build_package(root, youtube.DEFAULT_CONFIG, "2026-12-15")
                self.assertTrue(package["upload_ready"])
                self.assertEqual(package["video"]["fps"], 30)
                self.assertEqual(package["upload_policy"], youtube.PRIVATE_POLICY)
                ready = youtube._validate_package(root)
                self.assertEqual(ready["video_path"], root / "MP4" / FINAL_NAME)
                self.assertEqual(ready["quality"], "final")



@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
class OpeningTransitionTests(unittest.TestCase):
    def test_native_24fps_ident_to_30fps_program_without_extra_frames(self):
        from day2.media import _opening_transition_filter

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def run(*args):
                return subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)],
                                      check=True, capture_output=True).stdout

            for filename, colour, fps, duration in (
                    ("ident.mp4", "red", 24, 8), ("program.mp4", "blue", 30, 2)):
                run("-f", "lavfi", "-i", f"color={colour}:s=320x180:r={fps}",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", duration, "-c:v", "libx264", "-c:a", "aac", root / filename)
            graph, fade = _opening_transition_filter(320, 180, Fraction(30), 8.0)
            self.assertAlmostEqual(fade, 0.4)
            output = root / "transition.mp4"
            run("-filter_complex_threads", 1, "-i", root / "ident.mp4",
                "-i", root / "program.mp4", "-filter_complex", graph,
                "-map", "[v]", "-map", "0:a:0", "-t", 8,
                "-c:v", "libx264", "-c:a", "aac", output)
            info = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(output),
            ]))
            video = next(s for s in info["streams"] if s["codec_type"] == "video")
            self.assertEqual(int(video["nb_frames"]), 240)
            self.assertTrue(any(s["codec_type"] == "audio" for s in info["streams"]))
            def pixel(at):
                return tuple(run("-ss", at, "-i", output, "-frames:v", 1,
                                 "-vf", "scale=1:1", "-pix_fmt", "rgb24",
                                 "-f", "rawvideo", "-")[:3])
            early, middle, late = pixel(1), pixel(7.75), pixel(7.9)
            self.assertGreater(early[0], early[2])
            self.assertGreater(min(middle[0], middle[2]), 35)
            self.assertGreater(late[2], late[0])


if __name__ == "__main__":
    unittest.main()
