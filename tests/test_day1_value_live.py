import asyncio
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vortex.day1_value_live import (_hero_stats, _optimise, _resolve_picks, _selection_scores,
                                    fetch_json, make_live_value_board, select_next_gw)
from vortex.day1_preflight import FPL_REQUEST_HEADERS
from vortex.day1_value_render import narration_parts, rewritten_value_narration

import numpy as np


def snapshot():
    team_ids = range(1, 21)
    teams = [{"id": i, "name": f"Club {i}", "short_name": f"C{i}",
              "code": i + 800} for i in team_ids]
    players = []
    position_counts = {1: 3, 2: 7, 3: 6, 4: 4}
    idx = 0
    for position, count in position_counts.items():
        for j in range(count):
            idx += 1
            players.append({
                "id": idx, "code": idx + 9000, "web_name": f"P{idx}",
                "first_name": "Player", "second_name": str(idx),
                "team": idx, "element_type": position,
                "status": "i" if idx == 20 else "a",
                "selected_by_percent": "14.0",
                "transfers_in_event": 2000 + idx,
                "transfers_out_event": 1000,
                "minutes": 900, "starts": 10,
                "points_per_game": "4.2", "form": "4.4",
                "expected_goal_involvements_per_90": "0.2",
                "ep_next": "4.4", "now_cost": 45 if j else 40,
            })
    fixtures = []
    for week in range(11, 16):
        for j in range(10):
            fixtures.append({
                "id": week*100+j, "event": week, "team_h": 2*j+1,
                "team_a": 2*j+2, "team_h_difficulty": 3,
                "team_a_difficulty": 3, "kickoff_time": None,
            })
    return {"bootstrap": {"events": [{"id": 11, "is_next": True}],
                           "elements": players, "teams": teams},
            "fixtures": fixtures}


class LiveValueTests(unittest.TestCase):
    def setUp(self):
        # Production exports are deliberately not compatible with these synthetic
        # fixtures. Restore the caller's environment even if a test fails.
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("VORTEX_DAY1_FDR_DIR", None)

    def test_value_board_loads_verified_fdr_for_matching_edition(self):
        snap = snapshot()
        snap["bootstrap"]["events"][0]["deadline_time"] = "2026-11-07T13:30:00Z"
        rows = []
        for fixture in snap["fixtures"]:
            for team, opponent, venue in (
                (fixture["team_h"], fixture["team_a"], "H"),
                (fixture["team_a"], fixture["team_h"], "A"),
            ):
                rows.append(dict(
                    fixture_id=fixture["id"], gameweek=fixture["event"],
                    kickoff=fixture["kickoff_time"], team_id=team,
                    opponent_id=opponent, venue=venue, attack_fdr=1,
                    defence_fdr=2, overall_fdr=1.5,
                ))
        raw = json.dumps(dict(season="2026-27", model_version="test",
                              execution_mode="live", rows=rows)).encode()
        manifest = dict(season="2026-27", model_version="test",
                        sha256={"forecasts.json": hashlib.sha256(raw).hexdigest()})
        baseline = make_live_value_board(snapshot=snap)
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ, {"VORTEX_DAY1_FDR_DIR": directory}
        ):
            root = Path(directory)
            (root / "forecasts.json").write_bytes(raw)
            (root / "manifest.json").write_text(json.dumps(manifest))
            board = make_live_value_board(snapshot=snap)
            self.assertIn("FPL-FDR", board["method"])
            self.assertGreater(board["projections"][0]["xpts"],
                               baseline["projections"][0]["xpts"])
            (root / "forecasts.json").write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "checksum"):
                make_live_value_board(snapshot=snap)

    def test_selection_objective_normalises_horizon_and_prioritises_next_week(self):
        scores = _selection_scores([25.0, 20.0], [4.0, 7.0], horizon_weeks=5)
        np.testing.assert_allclose(scores, [4.4, 5.8])
        # A shorter remaining season is averaged over its actual horizon too.
        short = _selection_scores([12.0], [4.0], horizon_weeks=2)
        np.testing.assert_allclose(short, [4.8])
        with self.assertRaisesRegex(ValueError, "horizon"):
            _selection_scores([10.0], [2.0], horizon_weeks=0)

    def test_value_squad_has_no_fixed_player_shortlist_and_uses_official_budget(self):
        path = Path(__file__).resolve().parents[1] / "vortex" / "day1_value_picks.json"
        preferences = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(preferences["budget"], 100)
        for position in ("goalkeepers", "defenders", "midfielders", "forwards"):
            self.assertEqual(preferences[position], [])
        self.assertEqual(preferences["alternatives"], {})

    def test_selected_players_expose_recent_form_minutes_and_model_coverage(self):
        snap = snapshot()
        history = [
            {"round": gw, "minutes": 0 if gw == 8 else 90,
             "starts": 0 if gw == 8 else 1, "total_points": gw % 6,
             "defensive_contribution": 10 if gw != 8 else 0}
            for gw in range(6, 11)
        ]
        snap["recent"] = {
            player["id"]: history for player in snap["bootstrap"]["elements"]
        }
        board = make_live_value_board(snapshot=snap)
        selected = board["starters"] + board["bench"]
        self.assertEqual(len(selected), 15)
        for player in selected:
            self.assertEqual(player["historySampleSize"], 5)
            self.assertEqual(len(player["recentForm"]), 5)
            self.assertEqual(player["expectedMinutesNextGW"], 72.0)
            self.assertEqual(player["modelSignal"], "STRONG")
            self.assertGreaterEqual(player["xPtsPerMillion"], 0)
        diagnostics = board["modelDiagnostics"]
        self.assertEqual(diagnostics["selected_history_coverage"], 1.0)
        self.assertEqual(diagnostics["selection_weights"], {
            "next_gameweek": 0.60, "available_horizon_average": 0.40,
        })
        self.assertIn("not an official FPL forecast", diagnostics["prediction_type"])
        self.assertEqual(board["selectionChanges"]["mode"], "fully_optimised")
        self.assertEqual(board["selectionChanges"]["added"], [])
        self.assertEqual(board["selectionChanges"]["omitted"], [])
        self.assertIsNone(board["preferredCost"])
        narration = " ".join(line for _, line in narration_parts(board))
        self.assertIn("research estimate, not a promise", narration)
        self.assertIn("available 5-Gameweek outlook", narration)

    def test_value_board_session_shares_public_fpl_headers(self):
        class FakeResponse:
            def raise_for_status(self):
                return None
            def json(self):
                return {"ok": True}

        class FakeSession:
            def __init__(self):
                self.kwargs = None
            def get(self, url, **kwargs):
                self.kwargs = kwargs
                return FakeResponse()

        session = FakeSession()
        self.assertEqual(fetch_json("https://fantasy.premierleague.com/api/bootstrap-static/",
                                    session=session), {"ok": True})
        self.assertEqual(session.kwargs["headers"], FPL_REQUEST_HEADERS)

    def test_injury_budget_formation_and_five_weeks(self):
        board = make_live_value_board(snapshot=snapshot())
        self.assertEqual(board["nextGameweek"], 11)
        self.assertEqual(len(board["starters"]), 11)
        self.assertEqual(len(board["bench"]), 4)
        self.assertLessEqual(board["totalCost"], 100)
        self.assertEqual(len(board["weeklyPlans"]), 5)
        self.assertEqual(len(board["projections"]), 5)
        self.assertNotIn(20, {p["id"] for p in board["starters"]+board["bench"]})
        self.assertEqual(len(board["nextFixtures"]), 10)
        self.assertTrue(all("ownership" in p and "minutesPerAppearance" in p
                            and "clubSpeechName" in p for p in board["starters"]))

    def test_gw_without_matches_has_no_points(self):
        snap = snapshot()
        snap["fixtures"] = [x for x in snap["fixtures"] if x["event"] != 15]
        board = make_live_value_board(snapshot=snap)
        self.assertEqual(board["projections"][-1]["xpts"], 0.0)

    def test_scene_five_uses_the_same_conversational_ryan_delivery(self):
        from day3.wcfh_delivery import PROFILE, VOICE
        from vortex import day1_value_render as renderer

        async def stream():
            yield {"type": "audio", "data": b"sample audio"}
            yield {"type": "WordBoundary", "offset": 2_500_000, "text": "Projected"}
            yield {"type": "WordBoundary", "offset": 5_000_000, "text": "points."}

        communicate = renderer.edge_tts.Communicate

        def offline_communicate(*args, **kwargs):
            voice = communicate(*args, **kwargs)
            voice.stream = stream
            return voice

        line = "Projected points."
        with tempfile.TemporaryDirectory() as tmp:
            with (patch.object(renderer.edge_tts, "Communicate", side_effect=offline_communicate) as voice,
                  patch.object(renderer, "duration", return_value=2.0),
                  patch.object(renderer, "run")):
                _, cues, _ = asyncio.run(renderer.render_voice([(42, line)], Path(tmp)))
        voice.assert_called_once_with(line, voice=VOICE, boundary="WordBoundary", **PROFILE)
        self.assertEqual(cues[0]["playerId"], 42)
        self.assertEqual([(cue["topic"], cue["start"]) for cue in cues[0]["readouts"]],
                         [("forecast", 0.25)])

    def test_playing_keeper_filter_and_hero_narration(self):
        snap = snapshot()
        snap["bootstrap"]["elements"][0].update(minutes=0, starts=0)
        board = make_live_value_board(snapshot=snap)
        picks = board["starters"] + board["bench"]
        self.assertEqual({p["id"] for p in picks if p["position"] == "GK"}, {2, 3})
        parts = narration_parts(board)
        self.assertCountEqual([pid for pid, _ in parts if pid], [p["id"] for p in picks])
        self.assertIn("ten defensive actions", " ".join(line for _, line in parts))

    def test_defcon_uses_only_played_appearances_before_deadline(self):
        history = [{"round": gw, "minutes": minutes, "starts": int(minutes >= 60),
                    "defensive_contribution": actions}
                   for gw, minutes, actions in [(8, 90, 10), (9, 0, 0), (10, 70, 9), (11, 90, 12)]]
        stats = _hero_stats({"minutes": 160, "goals_scored": 1}, history, 11)
        self.assertEqual((stats["defconHits"], stats["defconAppearances"]), (1, 2))
        self.assertEqual(stats["minutesPerStart"], 80)
        self.assertEqual(stats["goals90"], .56)
        self.assertIsNone(stats["xa90"])

    def test_budget_retains_preferred_core_and_uses_midfield_replacement(self):
        players = snapshot()["bootstrap"]["elements"]
        preferred = {i: players[i - 1]["element_type"]
                     for i in [1, 2, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 17, 18, 19]}
        costs = [6.0] * len(players)
        costs[10] = 19
        scores = [5.0] * len(players)
        choices = _optimise(players, costs, scores, scores, np.full(len(players), 90.0),
                            budget=101, preferred=preferred, options={16: 11})
        self.assertEqual({p["id"] for p in choices}, set(preferred) - {11} | {16})

    def test_requested_alias_resolves_without_an_id(self):
        preferences = dict(goalkeepers=[], defenders=[], midfielders=["Bruno Fernandes"],
                           forwards=[], alternatives={"Bruno Fernandes": ["Pascal Groß"]})
        players = [
            dict(id=1, element_type=3, first_name="Bruno", second_name="Borges Fernandes", web_name="B.Fernandes"),
            dict(id=2, element_type=3, first_name="Pascal", second_name="Groß", web_name="Groß"),
        ]
        self.assertEqual(_resolve_picks(players, preferences), ({1: 3}, {2: 1}, []))

    def test_gw35_to_gw38_keep_only_remaining_official_gameweeks(self):
        for gw in (35, 36, 37, 38):
            with self.subTest(gameweek=gw):
                snap = snapshot()
                # A GW35-38 snapshot needs season-to-date starts/minutes. Ten
                # starts is correctly rejected by the existing eligibility gate.
                for player in snap["bootstrap"]["elements"]:
                    player["starts"] = 32
                    player["minutes"] = 2880
                snap["bootstrap"]["events"] = [{"id": gw, "is_next": True}]
                snap["fixtures"] = [
                    {**fixture, "event": gw + fixture["event"] - 11,
                     "id": (gw + fixture["event"] - 11) * 100 + fixture["id"] % 100}
                    for fixture in snap["fixtures"]
                    if gw + fixture["event"] - 11 <= 38
                ]
                board = make_live_value_board(snapshot=snap)
                remaining = list(range(gw, 39))
                self.assertEqual([row["gameweek"] for row in board["weeklyPlans"]], remaining)
                self.assertEqual([row["gameweek"] for row in board["projections"]], remaining)
                self.assertEqual(board["forecastHorizonWeeks"], len(remaining))
                self.assertEqual(board["forecastEndGameweek"], 38)
                self.assertEqual(len(board["starters"]), 11)
                self.assertEqual(len(board["bench"]), 4)

    def test_never_generate_gameweek_39(self):
        with self.assertRaises(ValueError):
            select_next_gw([{"id": 39, "is_next": True}])

    def test_missing_next_gw_fails_closed(self):
        with self.assertRaises(ValueError):
            select_next_gw([{"id": 11, "is_next": False}])


if __name__ == "__main__":
    unittest.main()


class RewrittenValueNarrationTests(unittest.TestCase):
    def test_board_bank_deadline_and_all_reveals_move_with_the_model(self):
        from test_day1_value_board import ValueBoardTests
        board = ValueBoardTests().build()
        board["deadlineUTC"] = "2026-11-07T14:30:00Z"
        parts = rewritten_value_narration(board)
        spoken = " ".join(line for _,line in parts)
        self.assertIn("Budget remaining: 25.0 million pounds", spoken)
        self.assertIn("Saturday at 9:30 a.m. Eastern time", spoken)
        self.assertIn("best-value defender", spoken)
        ids = [i for i,_ in parts if i is not None]
        self.assertEqual(set(ids),{p["id"] for p in board["starters"] + board["bench"]})
        self.assertEqual(ids[0],next(p["id"] for p in board["starters"] if p["captain"]))
