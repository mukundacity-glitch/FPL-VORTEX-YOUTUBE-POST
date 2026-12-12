import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from day2.math_alignment import player_forecast, build
from day2 import diagnostic


class Day1Parity(unittest.TestCase):
    def setUp(self):
        self.p = dict(id=1, team=1, element_type=3, status="a",
                      points_per_game="5", form="6", ep_next="5.8",
                      expected_goal_involvements_per_90="0.6", minutes=810, starts=10)
        self.h = [{"minutes": m} for m in [90,80,70,90,60]]
        self.f = [dict(id=1,event=15,team_h=1,team_a=2),
                  dict(id=2,event=15,team_h=3,team_a=1),
                  dict(id=3,event=17,team_h=1,team_a=3)]
        self.r = {(1,1):{"overall_fdr":2.5},(2,1):{"overall_fdr":4.5},
                  (3,1):{"overall_fdr":1.5}}

    def test_day1_exact_points_double_blank_and_minutes(self):
        from vortex.day1_value_live import _recent_minutes, _status_factor, _model_points
        m = _recent_minutes(self.p,self.h)
        expected = round(.75 * (_model_points(self.p,2.5,m) +
                                 _model_points(self.p,4.5,m)) + .25*5.8*_status_factor(self.p),3)
        result = player_forecast(self.p,self.h,self.f,(15,16,17),self.r)
        self.assertEqual(result.points,(expected,0.0,_model_points(self.p,1.5,m)))
        self.assertEqual(result.next_minutes,round(m*2,1))
        self.assertEqual(result.total(3),round(sum(result.points),3))

    def test_single_and_injury(self):
        from vortex.day1_value_live import _recent_minutes,_model_points
        result = player_forecast(self.p,self.h,self.f[:1],(15,),self.r)
        self.assertEqual(result.points,(_model_points(self.p,2.5,_recent_minutes(self.p,self.h),True),))
        self.assertEqual(player_forecast(dict(self.p,status="i"),self.h,self.f,(15,),self.r).next_minutes,0)
        self.assertEqual(player_forecast(dict(self.p,status="i"),self.h,self.f,(15,),self.r).total(1),0)

    def test_no_unverified_fdr(self):
        with self.assertRaisesRegex(ValueError,"verified FPL-FDR"):
            build({"events":[{"id":15,"is_next":True}],"elements":[self.p]},self.f,{},ratings=None)

    def test_actual_day1_value_board_matches_selected_players(self):
        import hashlib
        import runpy
        from vortex.day1_value_live import make_live_value_board
        from vortex.day1_fdr import load_fixture_ratings
        snap = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                  "tests/test_day1_value_live.py"))["snapshot"]()
        boot, fixtures = snap["bootstrap"], snap["fixtures"]
        boot["events"][0]["deadline_time"] = "2026-11-07T13:30:00Z"
        snap["recent"] = {p["id"]: [{"round":gw, "minutes":90 if gw != 8 else 0,
                                       "starts":int(gw != 8), "total_points":4}
                                      for gw in range(6,11)] for p in boot["elements"]}
        rows = []
        for f in fixtures:
            for team, opp, venue in ((f["team_h"],f["team_a"],"H"),
                                      (f["team_a"],f["team_h"],"A")):
                rows.append(dict(fixture_id=f["id"],gameweek=f["event"],
                                 kickoff=f["kickoff_time"],team_id=team,opponent_id=opp,
                                 venue=venue,attack_fdr=1,defence_fdr=2,overall_fdr=1.5))
        raw = json.dumps(dict(season="2026-27",model_version="test",
                              execution_mode="live",rows=rows)).encode()
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ",
                    {"VORTEX_DAY1_FDR_DIR":directory}):
            root=Path(directory)
            (root/"forecasts.json").write_bytes(raw)
            (root/"manifest.json").write_text(json.dumps(dict(season="2026-27",
                model_version="test",sha256={"forecasts.json":hashlib.sha256(raw).hexdigest()})))
            edition=build(boot,fixtures,snap["recent"],
                          ratings=load_fixture_ratings("2026-27",fixtures,range(11,16)))
            board=make_live_value_board(snapshot=snap)
            for p in board["starters"] + board["bench"]:
                common=edition.players[p["id"]]
                self.assertAlmostEqual(p["nextGwXpts"], common.total(1), delta=.011)
                self.assertEqual(p["expectedMinutesNextGW"], common.next_minutes)

    def test_failure_summary_has_no_exception_message(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ",{"DAY2_SHARED_ROOT":directory}):
            diagnostic.stage("notebook-cell",4)
            diagnostic.record_failure(ValueError("secret raw private data"))
            data=json.loads((Path(directory)/"day2_diagnostic.json").read_text())
            self.assertEqual(data,{"stage":"notebook-cell","cell":4,"error_type":"ValueError"})
