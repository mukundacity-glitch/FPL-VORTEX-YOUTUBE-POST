import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from wc_fh.run_notebook import prepare_cells, request_controls
from wc_fh.v3.binding import weeks


class LocalV3(unittest.TestCase):
    def test_production_notebook(self):
        path = Path(__file__).parent / "v3" / "WC_FH_source.ipynb"
        cells = prepare_cells(json.loads(path.read_bytes()), request_controls({}))
        sources = {label: source for _, label, source in cells}
        self.assertIn("wc_fh.v3.model.fdr.vendor", sources["1"])
        self.assertIn("wc_fh.v3.binding import weeks", sources["2"])
        self.assertNotIn("rolling-xg-shrinkage-bps-2026-v1", sources["2"])
        self.assertNotIn("ARCHIVE_ONLY_LEGACY_PNG_REMOVED", sources["7"])
        self.assertIn("VX_WC_ENGINE.scores", sources["8"])
        self.assertIn("projection_data=_VX_GW_SCORES", sources["11"])

    def test_double_blank_and_pending(self):
        fixtures = [dict(fixture_id=i, source="model", opponent="ABC", home=True) for i in [1, 2]]
        match = dict(appearance_points=2., goal_points=1., assist_points=.3, clean_sheet_points=.5,
                     save_points=0., penalty_save_points=0., bonus_points=.1, defcon_points=.2,
                     negative_event_deductions=-.1, goals_conceded_deduction=0., analytical_xpts=4.,
                     team_id=3, expected_minutes=77., start_probability=.9, appearance_probability=.95,
                     sixty_minute_probability=.8, fixture_rest_days=5, minutes_congestion_multiplier=1.,
                     expected_goals=.2, expected_assists=.1, npxg_per90=.2, xa_per90=.1,
                     defcon_probability=.1, model_version="V3")
        first = dict(fixture_count=2, analytical_xpts=8., expected_minutes=154.,
                     start_any_probability=.99, pending_fixture_ids=[])
        blank = dict(fixture_count=0, analytical_xpts=0., expected_minutes=0.,
                     start_any_probability=0., pending_fixture_ids=[])
        engine = SimpleNamespace(gws=[37, 38], weekly={(1, 37): first, (1, 38): blank},
            matches={(1, 1): match, (1, 2): match}, fixture_scores={},
            fdr=SimpleNamespace(for_team=lambda t, w, p: fixtures if w == 37 else []))
        rows = weeks(engine, 1, 3, "MID")
        self.assertEqual([r["gameweek_expected_points"] for r in rows], [8., 0.])
        self.assertEqual(rows[0]["expected_minutes"], 154.)
        engine.fixture_scores.clear()
        blank.update(pending_fixture_ids=[3], analytical_xpts=None)
        self.assertEqual(weeks(engine, 1, 3, "MID"), [])
        self.assertFalse(engine.fixture_scores)
