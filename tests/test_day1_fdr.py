import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vortex.day1_fdr import load_fixture_ratings
from vortex.day1_value_live import _week_ratings


class Day1FdrTests(unittest.TestCase):
    def test_verified_fpl_fdr_matches_fixture_and_scene_five_ratings(self):
        fixture = dict(id=7, event=16, team_h=1, team_a=2, kickoff_time="2026-12-12T15:00:00Z")
        rows = [
            dict(fixture_id=7, gameweek=16, kickoff=fixture["kickoff_time"],
                 team_id=team, opponent_id=opponent, venue=venue,
                 attack_fdr=attack, defence_fdr=defence, overall_fdr=(attack + defence) / 2)
            for team, opponent, venue, attack, defence in ((1, 2, "H", 1, 2), (2, 1, "A", 4, 5))
        ]
        forecast = dict(season="2026-27", model_version="test", execution_mode="live", rows=rows)
        raw = json.dumps(forecast).encode()
        manifest = dict(season="2026-27", model_version="test",
                        sha256={"forecasts.json": hashlib.sha256(raw).hexdigest()})

        with tempfile.TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"VORTEX_DAY1_FDR_DIR": directory}
        ):
            root = Path(directory)
            (root / "forecasts.json").write_bytes(raw)
            (root / "manifest.json").write_text(json.dumps(manifest))
            ratings = load_fixture_ratings("2026-27", [fixture], (16, 17))
            self.assertEqual(ratings[7, 1]["attack_fdr"], 1)
            self.assertEqual(_week_ratings([fixture], 1, 16, ratings), [(7, 1.5)])
            self.assertEqual(_week_ratings([fixture], 2, 16, ratings), [(7, 4.5)])
            with self.assertRaisesRegex(ValueError, "schedule changed"):
                load_fixture_ratings("2026-27", [dict(fixture, kickoff_time=None)], (16,))
            with self.assertRaisesRegex(ValueError, "season"):
                load_fixture_ratings("2025-26", [fixture], (16,))
            (root / "forecasts.json").write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_fixture_ratings("2026-27", [fixture], (16,))
