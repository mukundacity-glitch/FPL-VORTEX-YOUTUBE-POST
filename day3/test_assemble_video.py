from __future__ import annotations

import unittest

from day3.assemble_video import build_narration_segments, build_slide_copy, _players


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


if __name__ == "__main__":
    unittest.main()
