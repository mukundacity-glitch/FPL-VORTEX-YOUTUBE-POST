import unittest
import hashlib
from PIL import Image
from pathlib import Path

from vortex.day1_broadcast import DESIGN, PROJECT, scene_manifest, season_label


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
        self.assertIn("RECENT POINTS", component)
        self.assertIn("PROJECTED xPts", component)
        self.assertIn("elapsed={seconds - cue.start}", component)
        self.assertIn("modelSignal", component)
        self.assertIn("expectedMinutesNextGW", component)
        self.assertIn(".vb-hero-trends", value_css)
        self.assertIn("Bank left", component)
        self.assertIn("forecastHorizonWeeks", component)
        self.assertIn("fiveGwXpts", component)

    def test_shared_branding_and_dynamic_season(self):
        scenes = scene_manifest(self.reports, 10, 11, 24,
                                review_status="FINAL", latest_completed=10,
                                season_start=2026)
        self.assertTrue(all(s["day"] == 1 for s in scenes))
        self.assertEqual([s["theme"] for s in scenes],
                         ["royal-vortex", "bronze-dynasty", "sapphire-elite", "emerald-arena"])
        self.assertTrue(all(s["season"] == "2026/27" for s in scenes))
        self.assertEqual(season_label(2027), "2027/28")
        self.assertEqual(season_label(2099), "2099/00")

    def test_original_supplied_pngs_are_preserved(self):
        assets = {
            "public/brand/fpl-vortex.png": ("eb3180c84ef04ca2cd3b4fdeb02496bc303a78db23dc7c81e589f67dc22e6849", "RGBA"),
            "public/brand/premier-league.png": ("585162c721522163f63022870bc1d02f59dcdc4de546125ee361d989640ee1e5", "RGBA"),
            "public/brand/social-footer.png": ("f0e3b5fc80b0f6a4e0e8d42551989c452acb9a71f0d333eb1ce7067e2f11d418", "RGBA"),
            "design-system/approved-reference.png": ("a6a255cf6d41e3caeb7d98175de6fa9b4b472cf38fbdcb4fb550f0d06010e4bc", "RGB"),
        }
        for name, (digest, mode) in assets.items():
            with self.subTest(asset=name):
                source = PROJECT / name
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), digest)
                with Image.open(source) as image:
                    self.assertEqual((image.format, image.mode), ("PNG", mode))

    def test_themes_fit_in_the_brand_frame(self):
        self.assertEqual(len(DESIGN["themes"]), 10)
        self.assertIn(DESIGN["defaultTheme"], DESIGN["themes"])
        self.assertLessEqual(set(DESIGN["sceneThemes"].values()), set(DESIGN["themes"]))
        layout = DESIGN["layout"]
        self.assertLess(layout["header"]["top"] + layout["header"]["height"], layout["content"]["y"])
        self.assertLess(layout["content"]["y"] + layout["content"]["height"], layout["footer"]["top"])
        self.assertEqual(DESIGN["master"], {"width": 7680, "height": 4320})

    def test_current_labels_and_media_durations(self):
        for review in (10, 24):
            scenes = scene_manifest(
                self.reports, review, review + 1, 24,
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
        scenes = scene_manifest(reports, 10, 11, 24,
                                review_status="FINAL", latest_completed=10)
        self.assertEqual([s["number"] for s in scenes], [1, 2, 3, 4, 5])
        self.assertEqual(scenes[4]["valueBoard"], board)
        self.assertEqual(scenes[4]["label"], "GW11")
        with self.assertRaisesRegex(ValueError, "gameweek disagree"):
            scene_manifest(self.reports + [{"key": "04_value_board", "duration": 60,
                                           "value_board": dict(board, nextGameweek=12)}],
                           10, 11, 24, review_status="FINAL", latest_completed=10)

    def test_wrong_gameweek_and_unverified_final_reviews_fail(self):
        for review, status in ((9, "FINAL"), (10, "UNKNOWN")):
            with self.assertRaises(ValueError):
                scene_manifest(
                    self.reports, review, 11, 24,
                    review_status=status, latest_completed=10,
                )

    def test_provisional_review_uses_the_week_preceding_preview(self):
        scenes = scene_manifest(self.reports, 11, 12, 24,
                                review_status="LIVE/PARTIAL", latest_completed=10)
        self.assertEqual([scene["label"] for scene in scenes], ["GW12", "GW11", "GW11", "GW12"])
