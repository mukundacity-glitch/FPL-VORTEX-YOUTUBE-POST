import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from vortex import day1_value_render as render


class Day1ValueRenderTests(TestCase):
    def setUp(self):
        players = [
            {"id": i, "name": f"Player {i}", "nextGwXpts": 5.0 if i == 1 else 4.1,
             "captain": i == 1, "viceCaptain": i == 2, "price": 5.5,
             "position": ("GK" if i in (1, 12) else "DEF" if i < 5
                          else "MID" if i < 10 else "FWD")}
            for i in range(1, 16)
        ]
        self.board = {"starters": players[:11], "bench": players[11:],
                      "nextGameweek": 16, "totalCost": 99.8, "bank": 0.2,
                      "forecastHorizonWeeks": 5, "fiveGwXpts": 245.1,
                      "deadlineUTC": "2026-12-19T11:00:00Z"}

    def fit(self, durations, allowance):
        measured = iter(durations)
        async def voice(parts, work):
            return (work / "narration.mp3",
                    [{"playerId": player, "text": text} for player, text in parts],
                    next(measured))
        with TemporaryDirectory() as work, patch.object(render, "render_voice", side_effect=voice):
            return asyncio.run(render.fit_value_narration(self.board, Path(work), allowance))

    def test_uses_compact_measured_audio_if_full_read_exceeds_real_export_budget(self):
        audio, cues, seconds, mode = self.fit((123.0, 74.5), 113.5)
        self.assertEqual((audio.parent.name, seconds, mode), ("compact", 74.5, "compact"))
        self.assertEqual([c["playerId"] for c in cues if c["playerId"] is not None], list(range(1,16)))
        text = " ".join(c["text"] for c in cues)
        for required in ("Gameweek 16", "99.8", "245.1", "Captain Player 1",
                         "Vice captain Player 2", "Bench:", "not guaranteed",
                         "deadline:", "5.0", "4.1"):
            self.assertIn(required, text)

    def test_keeps_full_read_when_it_fits(self):
        self.assertEqual(self.fit((105.0,), 113.5)[-1], "full")

    def test_fails_closed_when_neither_read_fits_including_tail_and_mux_margin(self):
        with self.assertRaisesRegex(RuntimeError, "full=123.0s, compact=112.5s"):
            self.fit((123.0, 112.5), 113.5)
