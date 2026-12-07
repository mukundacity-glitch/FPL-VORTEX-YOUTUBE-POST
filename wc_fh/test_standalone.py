from __future__ import annotations
import unittest
import subprocess
import shutil
from datetime import datetime, timezone, timedelta
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from wc_fh.model import build_pool, make_catalog, make_plan, BUDGET
from wc_fh.controls import request_controls, controls_for_chip
from wc_fh.broadcast import graphic, scene_copy, encode_still, W, H
from wc_fh.standalone_support import _probe_video
from wc_fh.standalone import relevant_digest

def fixture():
    teams=[dict(id=i,name=f"Club {i}",short_name=f"C{i}") for i in range(1,9)]
    elements=[]
    for pos,count in [(1,5),(2,10),(3,10),(4,7)]:
        for i in range(count):
            pid=len(elements)+1
            elements.append(dict(id=pid,web_name=f"Player {pid}",team=(pid-1)%8+1,element_type=pos,
                                 now_cost=45+i,ep_next=str(2+i/4),form=str(2+i/3),points_per_game="3.0",
                                 status="a",chance_of_playing_next_round=100))
    fixtures=[]
    for week in range(13,19):
        for home in (1,3,5,7):
            fixtures.append(dict(id=len(fixtures)+1,event=week,team_h=home,team_a=home+1,finished=False,
                                 team_h_difficulty=2+(week+home)%3,team_a_difficulty=3))
    return dict(next_gameweek=13,deadline=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),
                teams=teams,elements=elements,fixtures=fixtures)

class StandaloneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=fixture()
        cls.weeks,cls.pool=build_pool(cls.data)
        cls.catalog=make_catalog(cls.data,cls.weeks,cls.pool)

    def test_both_legal_budget_and_horizon(self):
        controls=request_controls({"WC_FH_CHIP":"Both"})
        for chip in ("Wildcard","Free Hit"):
            plan=make_plan(self.catalog,controls_for_chip(controls,chip),self.weeks,self.pool)
            self.assertLessEqual(plan["cost"],BUDGET)
            self.assertEqual(len(plan["players"]),15)
            self.assertLessEqual(max(Counter(p["club_id"] for p in plan["players"]).values()),3)
            self.assertEqual(len(plan["lineups"]),6 if chip=="Wildcard" else 1)
            self.assertEqual(len(plan["lineups"][0]["starting_xi"]),11)

    def test_future_projection_not_repeated_ep(self):
        player=self.pool[0]
        self.assertEqual(player["weekly_points"][13],2)
        self.assertNotEqual(player["weekly_points"][14],2)
        data=fixture()
        data["elements"][0]["status"]="i"
        self.assertFalse(build_pool(data)[1][0]["eligible"])

    def test_freshness_ignores_unrelated_but_catches_price(self):
        data=fixture()
        a=relevant_digest(data,{1},[13])
        data["elements"][1]["now_cost"]+=1
        self.assertEqual(a,relevant_digest(data,{1},[13]))
        data["elements"][0]["now_cost"]+=1
        self.assertNotEqual(a,relevant_digest(data,{1},[13]))

    def test_four_native_graphics_preserve_brand(self):
        controls=request_controls({"WC_FH_CHIP":"Wildcard"})
        plan=make_plan(self.catalog,controls,self.weeks,self.pool)
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/"master.png"
            Image.new("RGB",(W,H),(70,22,88)).save(src)
            for idx,scene in enumerate(scene_copy(plan)):
                out=graphic(src,Path(tmp)/f"{idx}.png",plan,scene,idx)
                with Image.open(out) as frame:
                    self.assertEqual(frame.size,(W,H))
                    self.assertEqual(frame.getpixel((10,10)),(70,22,88))
                    self.assertEqual(frame.getpixel((3800,2100)),(70,22,88))


    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_native_4k_animated_video_smoke(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"slide.png"
            Image.new("RGB",(W,H),(15,25,35)).save(src)
            audio=root/"tone.wav"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi",
                "-i","sine=frequency=440:sample_rate=48000:duration=0.5",str(audio)],check=True,timeout=60)
            mp4=root/"motion.mp4"
            encode_still(src,audio,mp4,0.5,music=audio,accent=(160,210,190))
            probe=_probe_video(mp4)
            self.assertEqual((probe["width"],probe["height"]),(W,H))
            self.assertEqual(probe["frame_rate"],"24/1")
            self.assertGreater(probe["duration"],0.4)
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-xerror","-i",
                            str(mp4),"-f","null","-"],check=True,timeout=60)

    def test_workflow_restores_original_notebook_and_private_delivery_order(self):
        workflow=(Path(__file__).resolve().parents[1]/".github/workflows/wc-fh.yml").read_text()
        self.assertIn("python -m wc_fh.run_notebook", workflow)
        self.assertIn("python -m wc_fh.drive_io restore", workflow)
        self.assertNotIn("python -m wc_fh.standalone", workflow)
        self.assertLess(workflow.index("id: render"), workflow.index("Save selected private YouTube drafts"))
        self.assertLess(workflow.index("Save selected private YouTube drafts"),
                        workflow.index("Save verified WC/FH outputs to private Drive"))
        self.assertNotIn("render_only", workflow)
        self.assertIn("success() && inputs.task == 'Render and upload'", workflow)
