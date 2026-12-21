from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from vortex.day1_value_reports import read_observation_archive, season_observations
from vortex.day1_value_render import value_narration_plan


class Day1PlayerReportsTests(TestCase):
    def test_newest_completed_fixture_must_be_covered(self):
        now = datetime.now(timezone.utc)
        events = [{"id": 15, "deadline_time": (now - timedelta(days=1)).isoformat()}]
        prior = {"id": 150, "event": 15, "team_h": 1, "team_a": 2, "finished": True,
                 "kickoff_time": (now - timedelta(hours=5)).isoformat(), "team_h_score": 1, "team_a_score": 0}
        latest = {**prior, "id": 151, "event": 16, "finished": False, "finished_provisional": True}
        events.append({"id": 16, "deadline_time": (now - timedelta(hours=8)).isoformat()})
        season = f"{now.year}–{(now.year + 1) % 100:02d}"
        period = {"season": season, "gameweek": 16, "fixtures": [prior, latest], "fixture_count": 2}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for matches in ([prior], [prior, latest]):
                archive = {"schema_version": 1, "next_gameweek": 17, "through_gameweek": 16,
                           "generated_at": now.isoformat(), "source_snapshot_at": now.isoformat(),
                           "source_commit": "commit", "period": {"season": season},
                           "bootstrap": {"events": events}, "fixtures": matches,
                           "live": {"15": {}, "16": {}}}
                raw = gzip.compress(json.dumps(archive).encode())
                receipt = {k: archive[k] for k in ("schema_version", "next_gameweek", "through_gameweek",
                                                   "generated_at", "source_commit")}
                receipt.update(complete=True, sha256=sha256(raw).hexdigest(),
                               verified_fixtures=len(matches))
                (root / "latest.json.gz").write_bytes(raw)
                (root / "status.json").write_text(json.dumps(receipt))
                if len(matches) == 1:
                    with self.assertRaisesRegex(ValueError, "coverage differs"):
                        read_observation_archive(root, period, 17, now=now)
                else:
                    self.assertEqual(read_observation_archive(root, period, 17, now=now)[0], archive)

    def test_double_counts_defcon_per_fixture_and_excludes_unfinished(self):
        def measures(actions, xg):
            return dict(minutes=90, goals_scored=0, expected_goals=xg, expected_assists=0,
                        defensive_contribution=actions, clean_sheets=0, total_points=2)

        players = [{"id": i, "code": i + 100, "team": 1, "element_type": 3} for i in range(1, 23)]
        explanations = [{"fixture": i, "stats": [{"identifier": "minutes", "value": 90}]} for i in (1, 2, 3)]
        records = [{"id": p["id"], "stats": {**measures(99, 9), "minutes": 270}, "explain": explanations} for p in players]
        archive = {"bootstrap": {"elements": players}, "live": {"16": {"elements": records}}}

        def fetch(path):
            pid = int(path.split("/")[2])
            return {"history": [{"element": pid, "round": 16, "fixture": fid, **measures(dc, xg)}
                                for fid, dc, xg in [(1, 11, 0.2), (2, 12, 0.3), (3, 23, 9.0)]]}

        rows = season_observations(
            archive["bootstrap"], {"fixtures": [{"id": i, "event": 16} for i in (1, 2)]},
            archive, fetch=fetch,
        )
        self.assertEqual(len(rows), 22)
        self.assertEqual(rows[0]["defcon_threshold_hits"], 1)
        self.assertEqual(rows[0]["appearance_fixture_ids"], [1, 2])
        self.assertAlmostEqual(rows[0]["expected_goals"], 0.5)

    def test_report_cards_follow_the_value_board_and_end_on_next_gameweek(self):
        player = {"id": 5, "name": "Anderson", "value": 60.0,
                  "details": {"defcon_threshold_hits": 6, "matches_played": 10,
                              "average_minutes": 85, "expected_minutes": 81}}
        slides = [{"key": key, "players": [player]} for key in ("defcon", "xg", "xpts")]
        board = {"playerReports": {"gameweek": 17, "throughGameweek": 16,
                                   "fixtureCount": 159, "provisional": True, "slides": slides}}
        parts, boundaries = value_narration_plan(board, lambda b: [(3, "Value"), (None, "Goodbye")])
        self.assertEqual(boundaries, {"defcon": 1, "xg": 3, "xpts": 5})
        self.assertIn("provisional", parts[1][1])
        self.assertIn("through Gameweek 16", parts[1][1])
        self.assertIn("Gameweek 17", parts[5][1])
        self.assertIn("armband", parts[5][1])
        self.assertIn("your first sub", parts[-1][1])
        self.assertEqual([parts[n + 1][0] for n in boundaries.values()], [5, 5, 5])
