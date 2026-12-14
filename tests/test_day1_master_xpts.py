"""Fail closed on incomplete/stale master editions; preserve exact fixture xPts."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import subprocess
import json
import unittest

from vortex.day1_master_xpts import (MASTER_COMMIT, MODEL, ENV, validate_edition,
                                    load_edition, fixture_index, presentation_frames, canonical_view,
                                    verify_master_checkout, CANONICAL_REQUIRED)

NOW = datetime(2026,12,12,12,tzinfo=timezone.utc)
STAMP = "2026-12-12T11:00:00Z"


def sample():
    boot = {"events":[{"id":1,"deadline_time":"2026-08-01T12:00:00Z"},
                      {"id":37,"deadline_time":"2027-05-12T13:00:00Z"}],
            "elements":[{"id":1,"code":101,"team":1},{"id":2,"code":102,"team":2}]}
    # Use a late-season fixture horizon but a fresh calculated timestamp.
    fixtures = [dict(id=fid,event=37,team_h=1,team_a=2,
                    kickoff_time=f"2027-05-{day:02}T15:00:00Z")
                for fid,day in [(7,13),(8,15)]]
    team = [dict(fixture_id=f["id"],gameweek=37,home_team_id=1,away_team_id=2,
                 kickoff_time=f["kickoff_time"]) for f in fixtures]
    rows = [dict(player_id=pid,player_code=100+pid,team_id=pid,fixture_id=fid,
                 gameweek=37,fixture_expected_points=xp,analytical_xpts=xp,
                 expected_minutes=80.,start_probability=.8,appearance_probability=.9,
                 sixty_minute_probability=.7,calculation_status="READY",
                 model_version=MODEL,forecast_timestamp=STAMP)
            for pid in (1,2) for fid,xp in [(7,4.123456789),(8,5.25)]]
    weekly = [dict(player_id=pid,team_id=pid,gameweek=gw,fixture_count=2 if gw==37 else 0,
                   coverage="complete" if gw==37 else "blank",
                   analytical_xpts=9.373456789 if gw==37 else 0.,
                   expected_minutes=160. if gw==37 else 0.)
              for pid in (1,2) for gw in (37,38)]
    doc = dict(schema="day1-live-forecast-v1",model="original",season="2026-27",
               start_gameweek=37,through_gameweek=38,cutoff=STAMP,calculated_at=STAMP,
               deadline=boot["events"][1]["deadline_time"],master_source_commit=MASTER_COMMIT,
               selected_player_model=MODEL,consumer_scope="day1_research_estimates",
               forecast_recomputed=True,production_enabled=False,tables=dict(
                   team_fixture=team,pending_fixtures=[],player_fixture=rows,player_gameweek=weekly))
    return doc,boot,fixtures


class MasterEditionTests(unittest.TestCase):
    def test_exact_fixture_and_double_gameweek_totals(self):
        doc,boot,fixtures=sample()
        validate_edition(doc,boot,fixtures,37,now=NOW)
        idx=fixture_index(doc,(37,38))
        self.assertEqual(idx[(1,101,1,37,7)],(4.123456789,80.))
        f,h= presentation_frames(doc)
        self.assertEqual(len(f),4)
        self.assertAlmostEqual(h.iloc[0].next_gw_xpts,9.373456789,places=12)
        self.assertAlmostEqual(h.iloc[0].xpts_5gw,9.373456789,places=12)
        self.assertEqual(h.iloc[0].expected_minutes_next_gw,160.)
        self.assertAlmostEqual(h.iloc[0].p_start_next_gw,.96)

    def test_reject_stale_changed_roster_and_schedule_and_drift(self):
        doc,boot,fixtures=sample()
        for mutated in (dict(doc,master_source_commit="other"),dict(doc,forecast_recomputed=False),
                        dict(doc,cutoff="2026-12-10T11:00:00Z")):
            with self.assertRaises(ValueError):
                validate_edition(mutated,boot,fixtures,37,now=NOW)
        for key,value in (("fixture_expected_points",99.),("player_code",999)):
            changed=deepcopy(doc)
            changed["tables"]["player_fixture"][0][key]=value
            with self.assertRaises(ValueError):
                validate_edition(changed,boot,fixtures,37,now=NOW)
        changed=deepcopy(fixtures)
        changed[0]["kickoff_time"]="2027-05-14T15:00:00Z"
        with self.assertRaisesRegex(ValueError,"schedule changed"):
            validate_edition(doc,boot,changed,37,now=NOW)
        changed=deepcopy(doc)
        changed["tables"]["player_gameweek"][0]["analytical_xpts"]=5.
        with self.assertRaisesRegex(ValueError,"reconcile"):
            validate_edition(changed,boot,fixtures,37,now=NOW)

    def test_checksum_and_required_source(self):
        doc,boot,fixtures=sample()
        with TemporaryDirectory() as directory:
            p=Path(directory)/"edition.json"
            raw=json.dumps(doc).encode()
            p.write_bytes(raw)
            p.with_suffix(".sha256").write_text(hashlib.sha256(raw).hexdigest())
            with patch.dict("os.environ",{ENV:str(p)}):
                self.assertEqual(load_edition(boot,fixtures,37,now=NOW),doc)
                p.write_bytes(raw+b" ")
                with self.assertRaisesRegex(ValueError,"checksum"):
                    load_edition(boot,fixtures,37,now=NOW)
        with patch.dict("os.environ",{ENV:"","VORTEX_DAY1_MASTER_REQUIRED":"1"}):
            with self.assertRaisesRegex(ValueError,"required"):
                load_edition(boot,fixtures,37,now=NOW)

    def test_pending_is_not_zero_or_a_usable_partial_sum(self):
        doc,boot,fixtures=sample()
        pending=dict(id=9,event=38,team_h=1,team_a=2,kickoff_time=None)
        fixtures.append(pending)
        doc["tables"]["pending_fixtures"].append(pending)
        for row in doc["tables"]["player_gameweek"]:
            if row["gameweek"]==38:
                row.update(coverage="pending",analytical_xpts=None,expected_minutes=None)
        validate_edition(doc,boot,fixtures,37,now=NOW)
        self.assertEqual(fixture_index(doc,(37,38)),{})
        _,h=presentation_frames(doc)
        self.assertTrue(h.empty)

    def test_production_consumers_use_the_shared_edition(self):
        root=Path(__file__).resolve().parents[1]
        notebook=(root/"1_final_day1.py").read_text()
        board=(root/"vortex/day1_value_live.py").read_text()
        workflow=(root/".github/workflows/day-1.yml").read_text()
        self.assertIn("presentation_frames(_vx_master_edition)",notebook)
        self.assertIn("player_model_rows=_vx_player_fixture.to_dict",notebook)
        self.assertIn("fixture_index(master, weeks)",board)
        self.assertIn("VORTEX_DAY1_MASTER_REQUIRED=1",workflow)

class CanonicalMasterTests(unittest.TestCase):
    def sample_master(self):
        legacy,boot,fixtures=sample()
        metadata=dict(season=legacy["season"],start_gameweek=37,through_gameweek=38,
                      calculated_at=STAMP,target_deadline=legacy["deadline"],
                      provider_commit="a"*40,selected_math={"player_forecast":MODEL},
                      official_source_sha256={"bootstrap-static/":"b"*64},
                      scope="fresh_draft_forecast_no_model_promotion",
                      excluded_history_gameweeks=[36])
        tables=dict(legacy["tables"])
        pending=tables.pop("pending_fixtures")
        tables["player_horizon"]=[]
        doc=dict(metadata=metadata,tables=tables,pending_fixtures=pending,
                 roster=[dict(player_id=p["id"],player_code=p["code"],team_id=p["team"])
                         for p in boot["elements"]])
        receipt=dict(schema_version=1,scope="verified_live_draft_no_consumer_activation",
                     engine_commit="c"*40,run_id="123",run_attempt="1",
                     source_sha256=metadata["official_source_sha256"],
                     rows={k:len(v) for k,v in tables.items()},
                     **{k:metadata[k] for k in ("season","start_gameweek","through_gameweek",
                         "calculated_at","target_deadline","provider_commit","selected_math")})
        raw=json.dumps(doc).encode()
        receipt["forecast_sha256"]=hashlib.sha256(raw).hexdigest()
        return raw,receipt,boot,fixtures

    def test_canonical_forecast_exact_unrounded_and_no_local_calculation(self):
        raw,receipt,boot,fixtures=self.sample_master()
        view=canonical_view(raw,receipt,boot,fixtures,37,now=NOW)
        self.assertFalse(view["forecast_recomputed"])
        self.assertEqual(view["master_run_id"],"123")
        self.assertEqual(view["excluded_history_gameweeks"],[36])
        self.assertEqual(fixture_index(view,(37,))[(1,101,1,37,7)],(4.123456789,80.))
        self.assertEqual(view["master_source_commit"],"c"*40)

    def test_canonical_rejects_checksum_metadata_staleness_and_roster_drift(self):
        raw,receipt,boot,fixtures=self.sample_master()
        with self.assertRaisesRegex(ValueError,"checksum"):
            canonical_view(raw+b" ",receipt,boot,fixtures,37,now=NOW)
        with self.assertRaisesRegex(ValueError,"receipt mismatch"):
            canonical_view(raw,dict(receipt,season="2025-26"),boot,fixtures,37,now=NOW)
        with self.assertRaisesRegex(ValueError,"Stale"):
            canonical_view(raw,receipt,boot,fixtures,37,now=datetime(2026,12,14,tzinfo=timezone.utc))
        boot["elements"][0]["team"]=2
        with self.assertRaisesRegex(ValueError,"roster changed"):
            canonical_view(raw,receipt,boot,fixtures,37,now=NOW)

    def test_production_never_accepts_local_legacy_forecast(self):
        legacy,boot,fixtures=sample()
        raw=json.dumps(legacy).encode()
        with TemporaryDirectory() as directory:
            p=Path(directory)/"edition.json"
            p.write_bytes(raw)
            p.with_suffix(".sha256").write_text(hashlib.sha256(raw).hexdigest())
            with patch.dict("os.environ",{ENV:str(p),CANONICAL_REQUIRED:"1"}):
                with self.assertRaisesRegex(ValueError,"canonical master receipt"):
                    load_edition(boot,fixtures,37,now=NOW)

    def test_contents_git_provenance(self):
        _,receipt,_,_=self.sample_master()
        with TemporaryDirectory() as directory:
            root=Path(directory)
            def git(*args):
                return subprocess.check_output(["git","-C",str(root),*args],text=True,stderr=subprocess.DEVNULL).strip()
            git("init")
            git("config","user.name","github-actions[bot]")
            git("config","user.email","41898282+github-actions[bot]@users.noreply.github.com")
            git("remote","add","origin","https://github.com/mukundacity-glitch/MY-FPL-DATA")
            git("commit","--allow-empty","-m","engine")
            receipt["engine_commit"]=git("rev-parse","HEAD")
            path=root/"exports"/"topic3_current"
            path.mkdir(parents=True)
            (path/"receipt.json").write_text(json.dumps(receipt))
            (path/"current-predictions.json.gz").write_bytes(b"fixture")
            git("add","exports")
            git("commit","-m","Archive selected FPL forecast and settled evaluation [skip ci]")
            self.assertEqual(verify_master_checkout(path,receipt),git("rev-parse","HEAD"))
            (path/"receipt.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"working tree changed"):
                verify_master_checkout(path,receipt)
            git("add","exports")
            git("commit","-m","unapproved edit")
            with self.assertRaisesRegex(ValueError,"not published together"):
                verify_master_checkout(path,receipt)
