import unittest
import hashlib
import tempfile
from unittest.mock import patch
from PIL import Image
from pathlib import Path

from vortex.day1_broadcast import scene_manifest, season_label, approved_brand_images, BRAND_CROPS


class Day1BroadcastTests(unittest.TestCase):
    reports = [
        {"key": key, "duration": duration}
        for key, duration in zip(
            ("00_intro", "gw_review", "03_projected_goals", "02_fdr"),
            (38.5, 180, 85.5, 240),
        )
    ]

    def test_value_board_explains_recent_form_and_projects_the_full_horizon(self):
        root = Path(__file__).resolve().parents[1]
        component = (root / "tools/day1-broadcast/ValueBoard.jsx").read_text(encoding="utf-8")
        value_css = (root / "tools/day1-broadcast/value-board.css").read_text(encoding="utf-8")
        rails = (root / "tools/day1-broadcast/index.jsx").read_text(encoding="utf-8")
        self.assertIn("RECENT POINTS", component)
        self.assertIn("PROJECTED xPts", component)
        self.assertIn("elapsed={seconds - cue.start}", component)
        self.assertIn("modelSignal", component)
        self.assertIn("expectedMinutesNextGW", component)
        self.assertIn(".vb-hero-trends", value_css)
        self.assertIn("Bank left", rails)
        self.assertIn("forecastHorizonWeeks", rails)
        self.assertIn("fiveGwXpts", rails)

    def test_shared_branding_and_dynamic_season(self):
        scenes = scene_manifest(self.reports, 10, 11, 24, "exact-vortex-logo",
                                review_status="FINAL", latest_completed=10,
                                league_logo="exact-league-logo", season_start=2026)
        self.assertTrue(all(s["logo"] == "exact-vortex-logo" for s in scenes))
        self.assertTrue(all(s["leagueLogo"] == "exact-league-logo" for s in scenes))
        self.assertTrue(all(s["season"] == "2026/27" for s in scenes))
        self.assertEqual(season_label(2027), "2027/28")
        self.assertEqual(season_label(2099), "2099/00")

    def test_landscape_brand_crops_preserve_original_pixels(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "_templates" / "template_a_source.png"
            source.parent.mkdir()
            master = Image.new("RGB", (1672, 941), (17, 93, 41))
            master.putpixel((16, 4), (241, 18, 55))
            master.putpixel((1387, 7), (31, 225, 193))
            master.save(source)
            raw = source.read_bytes()
            sha = hashlib.sha1(f"blob {len(raw)}".encode() + b"\x00" + raw).hexdigest()
            with patch("vortex.day1_broadcast.MASTER_A_BLOB", sha):
                for logo, box in zip(approved_brand_images(temp), BRAND_CROPS):
                    with Image.open(BytesIO(logo)) as actual:
                        self.assertEqual(actual.size, master.crop(box).size)
                        self.assertEqual(actual.tobytes(), master.crop(box).tobytes())
            with self.assertRaisesRegex(ValueError, "differs from approved"):
                approved_brand_images(temp)

    def test_current_labels_and_media_durations(self):
        for review in (10, 24):
            scenes = scene_manifest(
                self.reports, review, review + 1, 24, "logo",
                review_status="FINAL", latest_completed=review,
            )
            self.assertEqual([s["label"] for s in scenes],
                             [f"GW{review+1}", f"GW{review}", f"GW{review}", f"GW{review+1}"])
            self.assertEqual([s["frames"] for s in scenes], [924, 4320, 2052, 5760])
            self.assertEqual([s["number"] for s in scenes], [1, 2, 3, 4])

    def test_five_scene_manifest_only_when_fifth_report_exists(self):
        board = {"nextGameweek": 11, "starters": [{} for _ in range(11)],
                 "bench": [{} for _ in range(4)]}
        reports = self.reports + [{"key": "04_value_board", "duration": 60,
                                   "value_board": board}]
        scenes = scene_manifest(reports, 10, 11, 24, "logo",
                                review_status="FINAL", latest_completed=10)
        self.assertEqual([s["number"] for s in scenes], [1, 2, 3, 4, 5])
        self.assertEqual(scenes[4]["valueBoard"], board)
        self.assertEqual(scenes[4]["label"], "GW11")
        with self.assertRaisesRegex(ValueError, "gameweek disagree"):
            scene_manifest(self.reports + [{"key": "04_value_board", "duration": 60,
                                           "value_board": dict(board, nextGameweek=12)}],
                           10, 11, 24, "logo", review_status="FINAL", latest_completed=10)

    def test_wrong_gameweek_and_unverified_final_reviews_fail(self):
        for review, status in ((9, "FINAL"), (10, "UNKNOWN")):
            with self.assertRaises(ValueError):
                scene_manifest(
                    self.reports, review, 11, 24, "logo",
                    review_status=status, latest_completed=10,
                )

    def test_provisional_review_uses_the_week_preceding_preview(self):
        scenes = scene_manifest(self.reports, 11, 12, 24, "logo",
                                review_status="LIVE/PARTIAL", latest_completed=10)
        self.assertEqual([scene["label"] for scene in scenes], ["GW12", "GW11", "GW11", "GW12"])
