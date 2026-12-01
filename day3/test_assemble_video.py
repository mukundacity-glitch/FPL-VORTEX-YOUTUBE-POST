from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from PIL import Image

from day3.assemble_video import (build_narration_segments, build_slide_copy, _players,
    _spoken_line, _measured_cues, _write_captions, render_graphic, _motion_filters, CARD_PANEL)


def sample_data(*, projections: bool = True) -> dict:
    def player(player_id, name, status, chance, ep, form, ownership):
        return {
            "id": player_id, "web_name": name, "team": 1, "element_type": 3,
            "now_cost": 100, "ep_next": str(ep) if projections and ep is not None else None,
            "form": str(form), "selected_by_percent": str(ownership),
            "status": status, "chance_of_playing_next_round": chance, "news": f"{name} news",
        }

    return {
        "next_gameweek": 13,
        "teams": [{"id": 1, "short_name": "ARS"}],
        "element_types": [{"id": 3, "singular_name_short": "MID"}],
        "elements": [
            player(1, "Available", "a", 100, 7.2, 6.5, 20.0),
            player(2, "Doubtful", "i", 50, 6.4, 5.9, 8.0),
            player(3, "Suspended", "s", 0, 10.0, 5.0, 1.0),
            player(4, "Unavailable", "u", 0, 12.0, 4.0, 0.5),
            player(5, "ZeroChance", "a", 0, 11.0, 3.0, 0.2),
        ],
        "fixtures": [],
    }


class Day3EditorialTests(unittest.TestCase):
    def test_full_roster_keeps_suspended_unavailable_and_zero_chance_players(self):
        rows = _players(sample_data())
        self.assertEqual({row["name"] for row in rows},
                         {"Available", "Doubtful", "Suspended", "Unavailable", "ZeroChance"})

        slides = build_slide_copy(sample_data(), "ROLL", "AUTO")
        availability = " ".join(slides[3]["lines"])
        for name in ("Suspended", "Unavailable", "ZeroChance", "Doubtful"):
            self.assertIn(name, availability)

    def test_projection_and_differential_candidates_exclude_unavailable_players(self):
        slides = build_slide_copy(sample_data(), "ROLL", "AUTO")
        projection_names = " ".join(slides[2]["lines"])
        differential_names = " ".join(slides[5]["lines"])
        self.assertIn("Available", projection_names)
        self.assertIn("Doubtful", projection_names)
        for name in ("Suspended", "Unavailable", "ZeroChance"):
            self.assertNotIn(name, projection_names)
            self.assertNotIn(name, differential_names)

    def test_captaincy_uses_recent_form_when_expected_points_are_missing(self):
        data = sample_data(projections=False)
        slides = build_slide_copy(data, "ROLL", "AUTO")
        captaincy = slides[7]
        self.assertIn("RECENT FORM ONLY", captaincy["kicker"])
        self.assertIn("Strongest recent-form comparison", captaincy["lines"][0])
        self.assertIn("Form 6.5", captaincy["lines"][0])
        self.assertNotIn("-1.0 EP", " ".join(captaincy["lines"]))

        narration = build_narration_segments(slides, data["next_gameweek"])
        self.assertIn("strongest available comparison", narration[7].lower())
        self.assertIn("recent-form comparison", narration[7].lower())
        self.assertNotIn("expected points comparison", narration[7].lower())

    def test_captaincy_retains_expected_points_when_available(self):
        data = sample_data()
        slides = build_slide_copy(data, "ROLL", "AUTO")
        captaincy = slides[7]
        self.assertIn("START WITH PROJECTION", captaincy["kicker"])
        self.assertIn("First projection to review", captaincy["lines"][0])
        self.assertIn("7.2 EP", captaincy["lines"][0])
        self.assertIn("expected points", build_narration_segments(slides, 13)[7].lower())


    def test_speech_is_plan_specific_and_expands_units(self):
        self.assertIn("10.2 million pounds", _spoken_line("£10.2m"))
        self.assertEqual(_spoken_line("DEFENDER"), "DEFENDER")
        data = sample_data()
        roll = build_narration_segments(build_slide_copy(data, "ROLL", "AUTO"), 13)
        transfer = build_narration_segments(build_slide_copy(data, "TRANSFER", "MANUAL"), 13)
        self.assertIn("rolling", roll[8])
        self.assertIn("making a transfer", transfer[8])
        self.assertNotEqual(roll[8], transfer[8])
        self.assertIn("50 per cent chance", transfer[2])

    def test_measured_captions_only_when_words_match(self):
        words = [{"text": "Hello", "offset": 1000000, "duration": 2000000},
                 {"text": "world", "offset": 4000000, "duration": 2000000}]
        self.assertEqual(_measured_cues("Hello world.", 1, words), [(0.1, 0.6, "Hello world.")])
        self.assertEqual(_measured_cues("Hello again.", 1, words), [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "captions.srt"
            self.assertEqual(_write_captions(["Hello world.", "Another scene."], [1, 1], [1.2, 1.2],
                start_offset=2, destination=path, word_timings=[words, []]), ["measured", "estimated"])
            self.assertIn("00:00:02,100 --> 00:00:02,600", path.read_text())
            self.assertIn("00:00:03,200", path.read_text())

    def test_dense_cards_keep_master_edges_and_fit_all_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "source.png", Path(tmp) / "result.png"
            Image.new("RGB", (1920, 1080), (115, 42, 100)).save(src)
            data = sample_data()
            for player in data["elements"]:
                player["news"] = "Late fitness assessment and further information expected after the manager briefing. " * 4
            data["elements"].append({**data["elements"][1], "id": 77, "web_name": "Another doubtful player"})
            for index, slide in enumerate(build_slide_copy(data, "TRANSFER", "AUTO"), 1):
                render_graphic(src, dst, slide, gameweek=13, scene_index=index)
                with Image.open(dst) as result:
                    self.assertEqual(result.size, (1920, 1080))
                    for point in ((20, 20), (1900, 20), (30, 1060), (1900, 1060)):
                        self.assertEqual(result.getpixel(point), (115, 42, 100))
                    self.assertNotEqual(result.getpixel((200, 400)), (115, 42, 100))
        self.assertEqual(_motion_filters(10, 1).count("drawbox="), 24)
        self.assertNotIn("zoompan", _motion_filters(10, 1))


if __name__ == "__main__":
    unittest.main()
