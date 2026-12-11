"""Exercise the actual Day 3 outro patch against the notebook's runtime contract."""
import re
import unittest

from day3 import run_notebook as runner


# Taken from the original Day 3 Drive notebook, cell 32. Dynamic values
# are representative only; no live API or paid voice service is needed.
ORIGINAL = """Before the Gameweek {NEXT_GW} deadline, here is what actually matters.
For attacking upside, Manchester City lead at 2.30 expected goals per fixture.
For clean sheets, Arsenal lead at 45 percent average probability.
Looking at the fixture run, Manchester United have the lowest average difficulty, at 2.1.
On captaincy, Erling Haaland leads my current forecast at 8.2 projected points, but late team news still matters.
Where I would be cautious, Sunderland have the toughest upcoming run, averaging 4.5 for difficulty.
For all-round strength, Arsenal combine 1.90 expected goals per fixture with a 42 percent clean-sheet probability.
Keep the decision grounded: secure minutes, then role, fixtures, and projected returns. Ownership tells you the risk; it should not make the decision for you.
Before you go, this is only the current picture. Before the next deadline, I will be back with updated projections, transfer moves, captaincy calls, and changes after the latest team news. Subscribe to Fantasy Premier League Vortex so you do not miss it. Drop your transfer and captaincy call in the comments, and follow Fantasy Premier League Vortex M on X for updates.
Thank you for watching. Good luck in Gameweek {NEXT_GW}. I will see you before the next deadline."""
BANNED = r"\b(?:model|first|second|third|fourth|fifth|sixth|final takeaway)\b"
CUES = (
    "Before the Gameweek", "For attacking upside", "For clean sheets",
    "Looking at the fixture run", "On captaincy", "Where I would be cautious",
    "For all-round strength", "Keep the decision grounded", "Before you go",
    "Thank you for watching",
)


class OutroContractTests(unittest.TestCase):
    def setUp(self):
        self.script = runner._patch_outro_narration(ORIGINAL).format(NEXT_GW=14)

    def assert_contract(self, script):
        self.assertIsNone(re.search(BANNED, script, flags=re.I))
        self.assertTrue(130 <= len(re.findall(r"\b[\w’'-]+\b", script)) <= 260)
        positions = [script.index(cue) for cue in CUES]
        self.assertEqual(positions, sorted(positions))
        for cue in CUES:
            self.assertEqual(script.count(cue), 1)

    def test_run_194_regression_is_fixed_without_losing_cues(self):
        broken = self.script.replace("Prioritise secure minutes", "Check minutes first")
        self.assertIsNotNone(re.search(BANNED, broken, flags=re.I))
        self.assert_contract(self.script)

    def test_run_208_outro_cannot_form_a_false_player_initial(self):
        # Use the notebook's initial/surname rule on the assembled script, not
        # individual lines: the previous CTA ended in X just before Thank.
        initials = re.compile(
            r"(?<![A-Za-z0-9])(?:[A-Z]\.\s*)+[A-Z][A-Za-z'’\-]+"
            r"(?:\s+[A-Z][A-Za-z'’\-]+)*(?![A-Za-z0-9])"
        )
        call_to_action = "Before you go, tell me which player you are still torn about starting."
        self.assertIn(call_to_action, self.script)
        broken = self.script.replace(call_to_action, "Before you go, follow FPL Vortex on X.")
        self.assertEqual(initials.findall(broken), ["X.\nThank"])
        for text in (self.script, " ".join(self.script.split())):
            self.assertEqual(initials.findall(text), [])
            self.assertEqual(initials.findall(text + " Captain A. Example."), ["A. Example"])
        self.assert_contract(self.script)

    def test_compatible_editorial_note_is_preserved(self):
        note = "For perspective, an independent writer favours banking a transfer."
        result = runner._with_outro_editorial(self.script, note)
        self.assertTrue(result.startswith(note + "\n\n"))
        self.assert_contract(result)

    def test_optional_note_cannot_break_timed_outro(self):
        for note in ("His first choice is to roll.", "The model favours a transfer.",
                     "An alternative. " * 150, "", "Final takeaway: hold.",
                     "On captaincy, a writer prefers a different player."):
            with self.subTest(note=note[:60]):
                result = runner._with_outro_editorial(self.script, note)
                self.assertEqual(result, self.script)
                self.assert_contract(result)

    def test_unselected_outro_stays_unselected(self):
        self.assertEqual(runner._with_outro_editorial("", "A writer favours a transfer."), "")


if __name__ == "__main__":
    unittest.main()
