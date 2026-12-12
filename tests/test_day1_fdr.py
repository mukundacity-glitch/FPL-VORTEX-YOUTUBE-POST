import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vortex.day1_fdr import load_fixture_ratings, canonical_team_projection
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


    def test_shared_team_goals_and_cs_are_exact_not_recomputed_poisson(self):
        fixture = dict(fixture_id=7, home_team_id=1, away_team_id=2,
                       model_lambda_home=1.1, model_lambda_away=1.2,
                       home_win_probability=0.3, draw_probability=0.3, away_win_probability=0.4)
        h = dict(projected_goals=2.37, projected_goals_against=0.83,
                 cs_probability=0.49, attack_fdr=1, defence_fdr=2,
                 win_probability=0.65, draw_probability=0.21, loss_probability=0.14,
                 model_version="incumbent", generated_at_utc="2026-12-12T13:00:00Z")
        a = dict(h, projected_goals=0.83, projected_goals_against=2.37,
                 cs_probability=0.13, attack_fdr=4, defence_fdr=5,
                 win_probability=0.14, loss_probability=0.65)
        ratings = {(7, 1): h, (7, 2): a}
        result = canonical_team_projection(fixture, ratings)
        self.assertEqual(result["model_lambda_home"], 2.37)
        self.assertEqual(result["model_lambda_away"], 0.83)
        self.assertEqual(result["home_clean_sheet_probability"], 0.49)
        self.assertEqual(result["away_clean_sheet_probability"], 0.13)
        self.assertEqual(result["home_win_probability"], 0.65)
        self.assertEqual(result["draw_probability"], 0.21)
        self.assertEqual(result["away_win_probability"], 0.14)
        self.assertEqual(fixture["home_win_probability"], 0.3)
        self.assertEqual(result["source_name"], "FPL-FDR")
        with self.assertRaisesRegex(ValueError, "outcome probabilities"):
            canonical_team_projection(fixture, {(7, 1): h, (7, 2): dict(a, win_probability=0.2)})
        with self.assertRaisesRegex(ValueError, "opposing outcome"):
            canonical_team_projection(fixture, {(7, 1): h, (7, 2): dict(a, win_probability=0.2, loss_probability=0.59)})
        self.assertEqual(fixture["model_lambda_home"], 1.1)
        self.assertEqual(canonical_team_projection(fixture, None), fixture)
        with self.assertRaisesRegex(ValueError, "Incoherent"):
            canonical_team_projection(fixture, {(7, 1): dict(h, cs_probability=1.2), (7, 2): a})
        with self.assertRaisesRegex(ValueError, "Mixed"):
            canonical_team_projection(fixture, {(7, 1): h, (7, 2): dict(a, model_version="other")})

    def test_notebook_uses_same_team_edition_for_graphics_and_brief(self):
        source = (Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text()
        self.assertIn("canonical_team_projection(_vx_brief_fixture, _vx_display_ratings)", source)
        self.assertIn("_vx_goal_frame = pd.DataFrame(_vx_brief_fixture_rows)", source)
        self.assertIn("_vx_probability_frame = _vx_goal_frame.copy()", source)

    def test_wc_fh_voice_profile(self):
        from vortex.day1_voice import VOICE, PROFILE, INTRO_PROFILE
        self.assertEqual(VOICE, "en-GB-RyanNeural")
        self.assertEqual(PROFILE, dict(rate="+7%", pitch="+0Hz", volume="+0%"))
        self.assertEqual(INTRO_PROFILE, dict(rate="+16%", pitch="+4Hz", volume="+0%"))

    def test_local_fdr_workflow_is_independent(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/day-1.yml").read_text()
        self.assertNotIn("gh run list", workflow)
        self.assertNotIn("gh run download", workflow)
        self.assertIn("python -m day1_math.fdr.live", workflow)
        self.assertIn("from vortex.day1_voice import", (root / "1_final_day1.py").read_text())
        from day1_math.fdr.vendor import verified_source, SOURCE_SHA256
        self.assertTrue(verified_source(SOURCE_SHA256))
        from day1_math.fdr.config import load
        from day1_math.fdr.forecast import forecasts
        from types import SimpleNamespace
        from datetime import datetime, timezone
        now = datetime(2026,12,10,tzinfo=timezone.utc)
        fixture = dict(id=7,event=16,team_h=1,team_a=2,kickoff_time="2026-12-12T15:00:00Z")
        boot = dict(teams=[dict(id=1,name="Home",short_name="HOM"),dict(id=2,name="Away",short_name="AWY")],
                    events=[dict(id=16,deadline_time="2026-12-12T13:30:00Z")])
        base = [dict(fixture_id=7,model_lambda_home=1.8,model_lambda_away=0.9)]
        available = {t:dict(attack_multiplier=1.,defence_multiplier=1.) for t in (1,2)}
        args = (boot,[fixture],base,SimpleNamespace(counts={}),None,{"selected":"baseline"},[],{},available,load(),now,now.isoformat())
        rows, _ = forecasts(*args)
        self.assertEqual(len(rows),2)
        import ast
        def definition(path, name):
            return next(ast.dump(n, include_attributes=False) for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == name)
        self.assertEqual(definition(root / "day1_math/fdr/forecast.py", "forecasts"),
                         definition(root / "fpl_fdr/pipeline.py", "forecasts"))
        self.assertAlmostEqual(rows[0]["win_probability"] + rows[0]["draw_probability"] + rows[0]["loss_probability"], 1.0)
        self.assertEqual(rows[0]["projected_goals"], rows[1]["projected_goals_against"])
