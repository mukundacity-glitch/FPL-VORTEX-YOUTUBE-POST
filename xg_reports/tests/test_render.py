"""Real template + actual notebook definitions, synthetic forecast data only."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import load_notebook
from analysis import render_boards

@unittest.skipUnless(os.environ.get("XG_RENDER_SMOKE")=="1","Run in dependency-backed smoke step")
class RenderSmoke(unittest.TestCase):
    def test_render_all_boards(self):
        from PIL import Image
        cwd=Path.cwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                n=load_notebook()
                self.assertEqual(n.OUTPUT_SIZE,(2160,3840))
                sides=[]
                for i in range(1,11):
                    for home in (True,False):
                        evidence={"venue_gc":1.2,"venue_gf":1.6,"venue_xg":1.7,"venue_xgc":1.25,"last5_gc":8}
                        sides.append(dict(team_id=i,team=f"T{i}",opponent="OPP (H)" if home else "OPP (A)",
                             fixture_id=i,goals=2.5-i/10,cs=.45-i/100,home=home,own_observed=evidence,opponent_observed=evidence))
                plan={"gw":16,"season":"2026-27","teams":{i:{"short_name":f"T{i}"} for i in range(1,11)},
                     "players":[dict(name=f"Player {i}",team=f"T{i}",xpts=6-i/10,xmins=85,price=7.5,xgi90=.65,ownership=25) for i in range(1,11)],
                     "sides":sides,"attack":[1],"defence":[1],"balanced":1}
                compare=[dict(home=f"T{i}",away="OPP",opta=.65,vortex=.55,gap=.10) for i in range(1,11)]
                render_boards(n,Path(td)/"out",plan,{"calculated_at":"2026-12-17T13:14:20+00:00"},compare,"User-supplied Opta article; not independently verified","MY-FPL-DATA observed match xG; matched to settled FPL scores")
                for i in range(1,4):
                    with Image.open(Path(td)/"out"/f"Analysis {i}.png") as im:
                        self.assertEqual(im.size,(2160,3840));im.verify()
                    cap=(Path(td)/"out"/f"Analysis {i}.txt").read_text()
                    self.assertLessEqual(n.x_len(cap.strip()),280)
            finally:os.chdir(cwd)
