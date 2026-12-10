import unittest
from day1_math.adapters.day3_phase10_availability import inputs, model_probability


def player(pid=1, status="a", chance=None, code=9):
    return dict(id=pid, code=code, team=20, status=status, chance_of_playing_next_round=chance)


class Phase10AvailabilityTests(unittest.TestCase):
    def test_exact_model_status_fallbacks(self):
        for status, expected in (("a", 1), ("d", .75), ("i", 0), ("s", 0), ("u", 0), ("n", .75)):
            self.assertEqual(model_probability(player(status=status)), expected)

    def test_explicit_official_probability_takes_precedence_even_at_zero(self):
        self.assertEqual(model_probability(player(status="a", chance=0)), 0)
        self.assertEqual(model_probability(player(status="i", chance=50)), .5)
        self.assertEqual(model_probability(player(status="d", chance=100)), 1)

    def test_refuses_invalid_or_missing_official_data(self):
        for chance in (True, "75", -1, 101, float("nan"), float("inf")):
            with self.subTest(chance=chance), self.assertRaisesRegex(ValueError, "official chance"):
                model_probability(player(chance=chance))
        with self.assertRaises(KeyError):
            model_probability({"status": "a"})
        with self.assertRaisesRegex(ValueError, "official availability status"):
            model_probability(player(status=" "))

    def test_join_uses_immutable_player_identity(self):
        self.assertEqual(inputs({"elements": [player(chance=75)]})[1],
                         dict(player_id=1, player_code=9, team_id=20, availability_probability=.75))
        for rows in ([player(), player(code=10)], [player(), player(pid=2)], [player(pid=0)]):
            with self.assertRaisesRegex(ValueError, "official player identity"):
                inputs({"elements": rows})


if __name__ == "__main__":
    unittest.main()
