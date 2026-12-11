import unittest
from day1_math.adapters.day3_bps import FIELDS, observed_proxy, profiles

def stats(**kw):
    return dict(dict.fromkeys(FIELDS,0),**kw)

class BpsTests(unittest.TestCase):
    def test_original_proxy_boundary_and_deductions(self):
        self.assertEqual(observed_proxy("DEF",stats(minutes=60, clean_sheets=1, yellow_cards=1)),12)
        self.assertEqual(observed_proxy("GK",stats(minutes=61, saves=3, penalties_saved=1, goals_conceded=1)),15)
        self.assertEqual(observed_proxy("MID",stats(minutes=90, goals_scored=1, assists=1)),33)

    def test_shrinkage_and_zero_exposure_position_fallback(self):
        roster={1:"GK",2:"DEF",3:"MID",4:"FWD",5:"FWD"}
        rows=[dict(player_code=i,gameweek=1,position=pos,stats=stats(minutes=90,bps=24))
              for i,pos in roster.items() if i!=5]
        out=profiles(rows,roster=roster,season="2026-27",settled_gameweeks=[1],target_gw=2)
        self.assertEqual(out[5]["bps_evidence_reliability"],0)
        self.assertEqual(out[5]["bps_residual_per90"],18)
        self.assertEqual(out[4]["bps_residual_sd_per90"],2)
        self.assertAlmostEqual(out[4]["bps_evidence_reliability"],1/13)
        for bad in (
            dict(rows=rows+rows),
            dict(rows=rows,season="2025-26"),
            dict(rows=rows,target_gw=1),
            dict(rows=rows,settled_gameweeks=[1,2],target_gw=3),
        ):
            args={"roster":roster,"season":"2026-27","settled_gameweeks":[1],"target_gw":2}
            args.update(bad)
            with self.assertRaises(ValueError): profiles(**args)

if __name__=="__main__":
    unittest.main()
