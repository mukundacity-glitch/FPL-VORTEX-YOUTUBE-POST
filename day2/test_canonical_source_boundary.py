"""Regression for canonical data isolation; no production/network/publish calls."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from day2 import shared
from day2.master import validate_coverage
from day2.model.fdr import live
from day2.ratings import load_fixture_ratings
from day2.decision_scripts import live_fields,facts


class SourceBoundary(unittest.TestCase):
    def setUp(self):
        now=datetime.now(timezone.utc)
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.gw=17
        self.kickoff=(now+timedelta(days=2)).isoformat()
        self.boot={"events":[{"id":i,"is_next":i==17,"deadline_time":(now+timedelta(days=1+(i-17)*7)).isoformat()} for i in range(1,39)],
                   "teams":[{"id":i} for i in range(1,21)],
                   "elements":[{"id":7,"code":77,"team":1,"now_cost":65,"selected_by_percent":"20",
                                "status":"a","total_points":60,"minutes":900}]}
        self.fixtures=[{"id":161,"event":17,"team_h":1,"team_a":2,"kickoff_time":self.kickoff}]
        self.archive={"bootstrap":self.boot,"fixtures":self.fixtures,
                      "manifest":{"sha256":"a"*64,"source_snapshot_at":now.isoformat()}}
        self.official={"elements":[{"id":7,"code":77,"team":1,"now_cost":99,"selected_by_percent":"90",
                                   "total_points":999,"minutes":999,"ep_next":"99","status":"i","news":"Injured",
                                   "chance_of_playing_next_round":25,"transfers_in_event":20,"transfers_out_event":40}]}

    def test_only_live_bootstrap_allowed_and_stats_from_master(self):
        root=self.root/"run"
        with patch.object(shared,"stage_profile"),patch.object(shared,"hub_revision",return_value="b"*40),patch.object(shared,"hub_archive",return_value=self.archive),patch.object(shared,"get_json",return_value=self.official) as api:
            receipt=shared.stage_run(root)
        api.assert_called_once_with("https://fantasy.premierleague.com/api/bootstrap-static/")
        p=json.loads((root/"bootstrap.json").read_text())["elements"][0]
        self.assertEqual((p["now_cost"],p["selected_by_percent"],p["total_points"],p["minutes"]),(99,"20",60,900))
        self.assertNotIn("ep_next",p)
        self.assertEqual((p["status"],p["chance_of_playing_next_round"],p["transfers_in_event"],p["transfers_out_event"]),("i",25,20,40))
        self.assertEqual(json.loads((root/"fixtures.json").read_text()),self.fixtures)
        self.assertEqual(receipt["fixtures"],"MY-FPL-DATA")
        self.assertNotIn("selected_by_percent",json.loads((root/"live_updates.json").read_text())[0])
        latest=deepcopy(self.archive);latest["bootstrap"]["elements"][0]["now_cost"]=66
        with patch.object(shared,"hub_archive",return_value=latest):
            shared.rebind_archive(root,"c"*40)
        self.assertEqual(json.loads((root/"bootstrap.json").read_text())["elements"][0]["now_cost"],99)
        self.assertEqual(json.loads((root/"bootstrap.json").read_text())["elements"][0]["status"],"i")

    def test_late_injury_is_flagged_and_withheld_from_buy_and_hold(self):
        from day2.card_episode import withhold_late_flags
        flagged=shared.late_flags(self.boot,shared.merge_live_updates(self.boot,shared.live_updates(self.official)))
        self.assertEqual(flagged,[7])
        evidence={"players":{7:{"BUY":{},"HOLD":{},"SELL":{}},8:{"BUY":{}}}}
        self.assertEqual(len(withhold_late_flags(evidence,flagged)),2)
        self.assertEqual(evidence["players"],{7:{"SELL":{}},8:{"BUY":{}}})

    def test_identity_mismatch_rejected(self):
        self.official["elements"][0]["team"]=2
        with self.assertRaisesRegex(ValueError,"identity changed"):
            shared.merge_live_updates(self.boot,shared.live_updates(self.official))

    def test_forecast_archive_fixture_mismatch_still_rejected(self):
        fixtures=deepcopy(self.fixtures);fixtures[0]["kickoff_time"]=(datetime.fromisoformat(self.kickoff)+timedelta(hours=1)).isoformat()
        doc={"cutoff":datetime.now(timezone.utc).isoformat(),"tables":{"team_fixture":[dict(fixture_id=161,gameweek=17,home_team_id=1,away_team_id=2,kickoff_time=self.kickoff)],"pending_fixtures":[]}}
        with self.assertRaisesRegex(ValueError,"schedule changed"):
            validate_coverage(doc,self.boot,fixtures,17)

    def test_canonical_team_adapter_does_not_call_live_client(self):
        stamp=datetime.now(timezone.utc).isoformat()
        team=dict(fixture_id=161,gameweek=17,home_team_id=1,away_team_id=2,kickoff_time=self.kickoff,forecast_timestamp=stamp,
                  model_version="MASTER",attack_fdr_home=2.3,defence_fdr_home=2.7,overall_fdr_home=2.5,
                  attack_fdr_away=3.3,defence_fdr_away=3.1,overall_fdr_away=3.2,model_lambda_home=1.8,model_lambda_away=.9,
                  home_clean_sheet_probability=.3,away_clean_sheet_probability=.1,home_win_probability=.6,draw_probability=.2,away_win_probability=.2)
        doc=dict(schema="day2-canonical-master-v1",season="2026-27",cutoff=stamp,selected_team_fdr_model="MASTER",master_run_id="42",forecast_sha256="a"*64,
                 tables=dict(team_fixture=[team],pending_fixtures=[]))
        with patch.dict(os.environ,VORTEX_DAY2_CANONICAL_REQUIRED="1",VORTEX_DAY2_FDR_DIR=str(self.root/"fdr")),patch("day2.shared.frozen",side_effect=lambda n:self.boot if n=="bootstrap" else self.fixtures),patch.object(live,"Client",side_effect=AssertionError("external forecast call")):
            live.generate(self.root/"fdr",self.root/"cache",17,validated_v3=lambda *_:doc)
            ratings=load_fixture_ratings("2026-27",self.fixtures,[17])
        self.assertEqual(ratings[161,1]["attack_fdr"],2.3)
        self.assertEqual(ratings[161,1]["projected_goals"],1.8)
        self.assertEqual(ratings[161,2]["source_name"],"MY-FPL-DATA")

    def test_narration_ignores_live_forecast(self):
        card={"player":self.boot["elements"][0],"next_projection":{"gameweek_expected_points":4.25},
              "last_three":{"total_points":9,"starts":3,"minutes":270},"upcoming":[],"next_five_xpts":20}
        update=live_fields(card,self.official["elements"][0])
        self.assertNotIn("ep_next",update);self.assertEqual(update["now_cost"],99)
        card["live_sell_fields"]={**update,"ep_next":99,"form":99,"cost_change_event":99,"yellow_cards":4}
        f=facts(card,{"last_appearances":[],"ownership_pct":20})
        self.assertEqual((f["ep_next"],f["form"],f["ownership"],f["status"]),(4.25,3,20,"i"))
        self.assertIsNone(f["cost_change"])
