import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import notebook_sources,target_event,REPORTS
from analysis import make_plan,opta_rows,valid_number
class Contracts(unittest.TestCase):
    def test_exact_notebook(self):
        self.assertEqual(len(REPORTS),8)
        self.assertEqual([i for _,i in notebook_sources()],[3,5,7,9])
        for source,i in notebook_sources(): compile(source,str(i),"exec")
    def test_deadline_not_hardcoded(self):
        b={"events":[{"id":16,"deadline_time":"2026-12-19T12:00:00Z"},
                     {"id":17,"deadline_time":"2026-12-26T12:00:00Z"}]}
        self.assertEqual(target_event(b,datetime(2026,12,20,tzinfo=timezone.utc))["id"],17)
    def test_probabilities(self):
        for x in (-1,1.1,float("nan"),True):
            with self.assertRaises(ValueError):valid_number(x,0,1)
    def test_opta_stale_or_wrong_gw(self):
        p={"season":"2026-27","gw":17,"sides":[]}
        with self.assertRaises(ValueError):
            opta_rows({"season":"2026-27","gameweek":16},p,datetime.now(timezone.utc))
    def test_opta_gap(self):
        p={"season":"2026-27","gw":16,"sides":[{"home":True,"team":"MCI","opponent":"HUL (H)","win":.418}]}
        payload={"season":"2026-27","gameweek":16,"as_of":"2026-12-17T12:00:00Z","source":"supplied",
                 "matches":[{"home":"MCI","away":"HUL","home_win":.631,"draw":.196,"away_win":.173}]}
        r=opta_rows(payload,p,datetime(2026,12,17,20,tzinfo=timezone.utc))
        self.assertAlmostEqual(r[0]["gap"]*100,21.3)
        payload["matches"][0]["draw"]=None
        payload["matches"][0]["away_win"]=None
        self.assertAlmostEqual(opta_rows(payload,p,datetime(2026,12,17,20,tzinfo=timezone.utc))[0]["gap"]*100,21.3)
        payload["matches"][0]["away_win"]=.5
        with self.assertRaises(ValueError):
            opta_rows(payload,p,datetime(2026,12,17,20,tzinfo=timezone.utc))
if __name__=="__main__": unittest.main()
