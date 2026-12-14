import unittest
from pathlib import Path

from vortex.day1_broadcast import scene_manifest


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

    def test_original_branding_and_4k_heading_scale(self):
        root = Path(__file__).resolve().parents[1]
        rails = (root / "tools/day1-broadcast/index.jsx").read_text(encoding="utf-8")
        css = (root / "tools/day1-broadcast/branding.css").read_text(encoding="utf-8")
        for asset in ("1.png", "2.png", "3.png"):
            self.assertIn(f"../../{asset}", rails)
            self.assertTrue((root / asset).is_file())
        self.assertNotIn("../../4.png", rails)
        self.assertIn("src={vortexLogo}", rails)
        self.assertIn("src={leagueLogo}", rails)
        self.assertIn("src={footerArtwork}", rails)
        self.assertIn("font-size: 40px; font-weight: 800", css)
        self.assertIn("font-size: 22px; font-weight: 600", css)
        self.assertIn("#0c1c2d", css)
        from vortex.day1_broadcast import CONTENT_TOP, CONTENT_HEIGHT
        self.assertEqual((CONTENT_TOP, CONTENT_HEIGHT), (104, 876))
        self.assertEqual(CONTENT_TOP + CONTENT_HEIGHT, 980)
        self.assertIn("vb-review-card", (root / "tools/day1-broadcast/ValueBoard.jsx").read_text())
        self.assertIn("876 / sourceHeight", rails)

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
