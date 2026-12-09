"""Non-publishing tests. Set DAY1_TEST_PLANNING_ZIP / DAY1_TEST_OFFICIAL_GZIP for archived replay."""
import base64
import gzip
import hashlib
import io
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from vortex.day1_master_planning import _fixtures, _json, admit, latest
from vortex.day1_master_value import value_board
from vortex.day1_master_brief import brief_inputs


class PlanningContracts(TestCase):
    def test_invalid_request_does_not_fetch(self):
        for fields in (dict(token=""),dict(target=True),dict(season="../unsafe")):
            params = dict(token="test",review=6,target=7,season="2030-31",
                          deadline=None,schedule=[],now=None,read=self.fail)
            params.update(fields)
            with self.assertRaisesRegex(ValueError,"Invalid Day 1"):
                latest(**params)

    def test_no_local_fallback_if_no_matching_master_ref(self):
        def read(path, token):
            self.assertEqual(path,"/git/matching-refs/heads/planning/2030-31-gw7-v3-")
            return [{"ref":"refs/heads/planning/2030-31-gw8-v3-oct01","object":{}}]
        with self.assertRaisesRegex(ValueError,"official target gameweek"):
            latest("test",review=6,target=7,season="2030-31",deadline=None,schedule=[],now=None,read=read)

    def test_strict_json(self):
        for raw in (b'{"a": 0, "a": 1}', b'{"a":NaN}', b'{"a":Infinity}'):
            with self.assertRaises(ValueError):
                _json(raw)

    def test_zip_path_allowlist(self):
        out=io.BytesIO()
        with ZipFile(out,"w") as z:
            z.writestr("../manifest.json",b"{}")
        with self.assertRaisesRegex(ValueError,"Unexpected planning ZIP"):
            admit(out.getvalue(),season="2030-31",review=6,target=7,deadline=None,schedule=[],now=None)

    def test_mismatched_fixture_ids(self):
        base=dict(gameweek=7, season="2030-31",kickoff_utc="2030-09-30T20:00:00Z",
                  projected_goals=1,projected_goals_against=1,clean_sheet_probability=.3,
                  win_probability=.3,draw_probability=.4,loss_probability=.3,
                  attack_fdr=3,defence_fdr=3,overall_fdr=3)
        with self.assertRaisesRegex(ValueError,"Conflicting team"):
            _fixtures([dict(base,fixture_id=21,team_id=1,opponent_id=2,venue="H"),
                       dict(base,fixture_id=21,team_id=2,opponent_id=3,venue="A")],season="2030-31",target=7)

    def test_bad_decision_never_calls_selection(self):
        with self.assertRaisesRegex(ValueError,"Invalid canonical squad"):
            value_board(dict(manifest={"target_gameweek":7},
                             forecasts={"decisions":{"generic_free_hit_draft":{"squad":[]}}},
                             decisions={}))


class ArchiveReplay(TestCase):
    def setUp(self):
        try:
            self.raw=Path(os.environ["DAY1_TEST_PLANNING_ZIP"]).read_bytes()
            official=gzip.decompress(Path(os.environ["DAY1_TEST_OFFICIAL_GZIP"]).read_bytes())
        except KeyError:
            self.skipTest("No opt-in private archive fixture")
        with ZipFile(io.BytesIO(self.raw)) as z:
            self.manifest=json.loads(z.read("manifest.json"))
        m=self.manifest
        deadline=datetime.fromisoformat(m["deadline"])
        self.args=dict(season=m["season"],review=m["review_gameweek"],target=m["target_gameweek"],
                       deadline=deadline,schedule=json.loads(official)["fixtures"],
                       now=deadline-timedelta(hours=3))

    def test_real_archive_produces_canonical_value_board(self):
        edition=admit(self.raw,**self.args)
        board=value_board(edition)
        self.assertEqual((len(board["starters"]),len(board["bench"])),(11,4))
        plan=next(p for p in edition["decisions"]["plans"] if p["decision"]=="generic_free_hit_one_week")
        self.assertEqual([p["id"] for p in board["starters"] if p["captain"]],[plan["captain_id"]])
        self.assertEqual(board["forecastAsOf"],self.manifest["forecast_calculated_at"])
        self.assertAlmostEqual(board["projections"][0]["xpts"],plan["captain_adjusted_xpts"])

    def test_brief_receives_exact_forecasts_and_as_of(self):
        edition=admit(self.raw,**self.args)
        mapped=brief_inputs(edition)
        tables=edition["forecasts"]["tables"]
        points={(r["fixture_id"],r["player_id"]):r["analytical_xpts"] for r in tables["player_fixture"] if r["gameweek"]==self.args["target"]}
        self.assertEqual({(r["fixture_id"],r["player_id"]):r["fixture_expected_points"]
                          for r in mapped["player_model_rows"]},points)
        home={r["fixture_id"]:r["attack_fdr"] for r in tables["team_fixture"] if r["venue"]=="H" and r["gameweek"]==self.args["target"]}
        self.assertEqual({r["fixture_id"]:r["attack_fdr_home"]
                          for r in mapped["fixture_model_rows"]},home)
        self.assertEqual({r["forecast_timestamp"] for r in mapped["player_model_rows"]},
                         {self.manifest["forecast_calculated_at"]})

    def test_schedule_changed_and_wrong_round_rejected(self):
        schedule=[f.copy() for f in self.args["schedule"]]
        next(f for f in schedule if f["event"]==self.args["target"])["kickoff_time"]="2030-09-30T21:00:00Z"
        with self.assertRaisesRegex(ValueError,"Target fixtures"):
            admit(self.raw,**dict(self.args,schedule=schedule))
        with self.assertRaisesRegex(ValueError,"gameweek"):
            admit(self.raw,**dict(self.args,target=self.args["target"]+1))

    def test_pre_deadline_clock_enforced(self):
        with self.assertRaisesRegex(ValueError,"deadline passed"):
            admit(self.raw,**dict(self.args,now=self.args["deadline"]))

    def test_latest_pins_actual_branch_commit(self):
        m=self.manifest
        d=datetime.fromisoformat(m["forecast_calculated_at"]).strftime("%b%d")
        season,target=m["season"],m["target_gameweek"]
        ref=f"refs/heads/planning/{season}-gw{target}-v3-{d.lower()}"
        sha="a"*40
        path=f"consumer/planning/{season}/GW{target}-{d.lower()}/FPL-Vortex-{season}-GW{target}-V3-{d}.zip"
        digest=hashlib.sha1(f"blob {len(self.raw)}\0".encode()+self.raw).hexdigest()
        def read(endpoint, token, **options):
            if endpoint.startswith("/git/matching-refs/"):
                return [dict(ref=ref,object=dict(sha=sha,type="commit"))]
            self.assertEqual(endpoint,f"/contents/{path}?ref={sha}")
            return dict(path=path,type="file",encoding="base64",
                        size=len(self.raw),sha=digest,content=base64.b64encode(self.raw).decode())
        release=latest("test",read=read,**self.args)
        self.assertEqual(release["commit"],sha)
