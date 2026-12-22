import unittest

from vortex.day1_intro_feature import form_line, next_game_blank


def rows(*mins, points=2):
    return [{"gw": i, "mins": m, "points": points if m else 0} for i, m in enumerate(mins)]


class IntroLineTests(unittest.TestCase):
    def test_each_case(self):
        self.assertIn("Across the last six games, he earned 6 ", form_line(rows(90, 90, 90, 0, 0, 0), {})[0])
        self.assertIn("In the 1 game he played, he earned 2 points. He missed 5 games.",
                      form_line(rows(90, 0, 0, 0, 0, 0), {})[0])
        injured = {"status": "i", "news": "Knee injury - Expected back 05 Jan"}
        line = form_line(rows(0, 0, 0, 0, 0, 0), injured)[0]
        self.assertIn("because of injury", line)
        self.assertIn("Expected back 05 Jan.", line)
        unknown = form_line(rows(0, 0, 0, 0, 0, 0), {"status": "a"})[0]
        self.assertIn("no official reason is listed", unknown)
        self.assertNotRegex(unknown, r"point|rotation")
        self.assertEqual(("", ""), form_line(rows(None, 90), {}))

    def test_blank(self):
        fixtures = [{"event": 17, "team_h": 1, "team_a": 2}]
        self.assertEqual("", next_game_blank({"team": 1, "status": "d"}, fixtures, 17))
        self.assertIn("no fixture", next_game_blank({"team": 3, "status": "a"}, fixtures, 17))
        self.assertIn("suspended", next_game_blank({"team": 1, "status": "s"}, fixtures, 17))


if __name__ == "__main__":
    unittest.main()
