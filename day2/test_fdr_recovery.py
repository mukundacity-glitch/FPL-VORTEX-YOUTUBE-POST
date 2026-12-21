import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from day2.model.fdr import live
from day2.ratings import load_fixture_ratings


class Recovery(unittest.TestCase):
    def setUp(self):
        now = datetime.now(timezone.utc)
        self.stamp = now.isoformat()
        kickoff = (now + timedelta(days=2)).isoformat()
        self.boot = dict(teams=[dict(id=i, name=str(i), short_name=str(i)) for i in (1, 2)],
                         elements=[dict(id=5)], events=[
                             dict(id=1, deadline_time=(now - timedelta(days=1)).isoformat()),
                             dict(id=2, deadline_time=(now + timedelta(days=1)).isoformat())])
        self.fixtures = [dict(id=1, event=1, team_h=2, team_a=1, started=True, finished=False,
                              team_h_score=None, team_a_score=None),
                         dict(id=2, event=2, team_h=1, team_a=2, kickoff_time=kickoff)]
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / "ratings"
        client = self.enterContext(patch.object(live, "Client")).return_value
        client.feed.side_effect = lambda name, *a, **k: SimpleNamespace(
            as_of_utc=self.stamp, data=self.fixtures if name == "fixtures" else self.boot)
        self.enterContext(patch.object(live, "module"))
        self.collect = self.enterContext(patch.object(live, "collect"))
        self.collect.side_effect = RuntimeError(
            "Feed unavailable: site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard")

    def test_live_match_and_espn_outage(self):
        def verified(boot, fixtures, gw):
            self.assertEqual((boot, fixtures, gw), (self.boot, self.fixtures, 2))
            return dict(cutoff=self.stamp, tables=dict(team_fixture=[
                dict(fixture_id=2, model_lambda_home=1.25, model_lambda_away=.9)]))
        live.generate(self.output, self.root / "cache", 2, validated_v3=verified)
        meta = json.loads((self.output / "forecasts.json").read_text())
        self.assertEqual(meta["selected_model"], "v3_team_rates")
        with patch.dict(os.environ, VORTEX_DAY2_FDR_DIR=str(self.output)):
            ratings = load_fixture_ratings(meta["season"], self.fixtures, [2])
        self.assertEqual(set(ratings), {(2, 1), (2, 2)})
        self.assertAlmostEqual(ratings[2, 1]["projected_goals"], 1.25, places=4)
        self.assertEqual(ratings[2, 1]["market_weight"], 0)

    def test_bad_identity_is_not_an_outage(self):
        self.collect.side_effect = RuntimeError("Fixture identity mismatch")
        with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
            live.generate(self.output, self.root / "cache", 2, validated_v3=lambda *_: None)

    def test_require_validated_edition(self):
        with self.assertRaisesRegex(ValueError, "Missing validated"):
            live.generate(self.output, self.root / "cache", 2, validated_v3=lambda *_: None)
