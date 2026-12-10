"""Boundary production contracts; offline test sounds are never evidence of Ryan."""
import copy
import shutil
import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from test_day1_adaptive import NOW, snap, finished, match
from vortex.day1_engine.snapshot import create_snapshot
from vortex.day1_engine.boundary_plan import plan, boundary_mode, KEYS
from vortex.day1_engine.boundary import optional_gw, still, voice_duration, verify_current
from vortex.day1_final_scenes import SCENE_KEYS
from PIL import Image,ImageChops


def named(s, **overrides):
    d=s.data
    for t in d["bootstrap"]["teams"]:
        t["name"]="Club "+str(t["id"])
    d["bootstrap"].update(overrides)
    return create_snapshot(d["bootstrap"],d["fixtures"],d["live"],observed_at=d["observed_at"],
                           source_times={k:v["retrieved_at"] for k,v in d["sources"].items()})

def cases():
    return {
        "season_opening":named(snap([match(1)],at=NOW-timedelta(hours=4))),
        "season_closing":named(snap([finished(1,event=2)],at=NOW+timedelta(days=8))),
        "blank_preview":named(snap([finished(1)])),
    }

class Boundary(unittest.TestCase):
    def test_three_modes_all_scenes_and_nullable_identity(self):
        for mode,s in cases().items():
            with self.subTest(mode=mode):
                e=plan(s)
                self.assertEqual(e["mode"],mode)
                self.assertEqual(tuple(x["key"] for x in e["scenes"]),SCENE_KEYS)
                self.assertEqual(len({i["narration"] for i in e["scenes"]}),5)
                for x in e["scenes"]:
                    self.assertTrue(x["detail"] and x["headline"])
                self.assertEqual(e["content_revision"],plan(s)["content_revision"])
        opening,closing,blank=(plan(s) for s in cases().values())
        self.assertEqual((opening["review_gw"],opening["preview_gw"]),(None,1))
        self.assertEqual((closing["review_gw"],closing["preview_gw"]),(2,None))
        self.assertIn("No previous gameweek",opening["scenes"][1]["headline"])
        self.assertIn("0 goals in completed fixtures",closing["scenes"][2]["headline"])
        self.assertIn("No fixtures assigned to GW2",blank["scenes"][0]["headline"])

    def test_standard_route_stays_standard(self):
        s=named(snap([finished(1),match(2,event=2)]))
        self.assertIsNone(boundary_mode(s))
        with self.assertRaisesRegex(ValueError,"standard"):
            plan(s)

    def test_invalid_or_missing_source_blocks(self):
        with self.assertRaisesRegex(ValueError,"Empty official"):
            boundary_mode(named(snap([])))
        opening=cases()["season_opening"]
        events=copy.deepcopy(opening.data["bootstrap"]["events"])
        events[1]["is_next"]=True
        with self.assertRaisesRegex(ValueError,"Inconsistent"):
            boundary_mode(named(opening,events=events))
        self.assertIsNone(optional_gw("null"))
        self.assertIsNone(optional_gw(""))
        self.assertEqual(optional_gw("38"),38)

    def test_preflight_routes_before_requiring_fabricated_review(self):
        from vortex import day1_preflight
        for mode,s in cases().items():
            data=s.data
            with self.subTest(mode=mode),patch.object(day1_preflight,"fetch_json",side_effect=[data["bootstrap"],data["fixtures"]]) as fetch,patch.object(day1_preflight,"datetime",wraps=day1_preflight.datetime) as clock:
                clock.now.return_value=day1_preflight.datetime.fromisoformat(data["observed_at"])
                out=day1_preflight.check_live(route_boundaries=True)
                self.assertEqual((out["route"],out["boundary_mode"]),("boundary",mode))
                self.assertEqual(fetch.call_count,2)

    def test_verify_latest_facts_after_render(self):
        ep=plan(cases()["blank_preview"])
        verify_current(ep,dict(ep,snapshot_id="new fetch, same visible facts"))
        changed=copy.deepcopy(ep)
        changed["scenes"][0]["headline"]="Updated deadline"
        with self.assertRaisesRegex(ValueError,"changed"):
            verify_current(ep,changed)

    def test_poster_preserves_brand_rails(self):
        e=plan(cases()["blank_preview"])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            original=Image.new("RGB",(3840,2160),"#131721")
            original.save(root/"art.png")
            still(root/"active.png",root/"art.png",e["scenes"][0],1,e)
            with Image.open(root/"active.png") as actual:
                delta=ImageChops.difference(original,actual)
                self.assertEqual(delta.getbbox(),(240,480,3601,1701))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg runtime required")
    def test_silence_is_not_narration(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            wav=Path(temp)/"silent.wav"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc","-t","1.5",str(wav)],check=True)
            with self.assertRaisesRegex(ValueError,"Silent"):
                voice_duration(wav)

# Optional heavyweight replay uses no network, credentials or real TTS.
# DAY1_RUN_4K_BOUNDARY_REPLAY=1 python -m unittest discover -s tests -p test_day1_boundary.py -v
@unittest.skipUnless(os.getenv("DAY1_RUN_4K_BOUNDARY_REPLAY")=="1","explicit full 4K media replay")
class BoundaryMediaReplay(unittest.TestCase):
    def test_three_boundary_videos_decode_to_five_verified_chapters_each(self):
        import subprocess
        from vortex.day1_engine.boundary import assemble
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            arts={}
            assets=os.getenv("DAY1_BOUNDARY_QA_ASSET_DIR")
            for label,color in (("A","#234856"),("B","#254756")):
                if assets:
                    import hashlib
                    from vortex.day1_engine.boundary import ART
                    arts[label]=Path(assets)/"_templates"/f"template_{label.lower()}_source.png"
                    raw=arts[label].read_bytes()
                    self.assertEqual(hashlib.sha1(f"blob {len(raw)}".encode()+bytes([0])+raw).hexdigest(),ART[label])
                else:
                    arts[label]=root/(label+".png")
                    Image.new("RGB",(1920,1080),color).save(arts[label])
            tone=root/"qa-tone.wav"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=240:sample_rate=48000","-t","1.2",str(tone)],check=True)
            for mode,s in cases().items():
                with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir=root) as work:
                    audit=assemble(plan(s),arts,tone,[tone]*5,Path(work))
                    self.assertEqual(audit["mode"],mode)
                    self.assertEqual(audit["scene_keys"],list(SCENE_KEYS))
                    self.assertEqual(len(audit["verified_final_scenes"]),5)
                    self.assertNotIn("voice",audit)  # QA sounds aren't labelled Ryan.
                    self.assertGreaterEqual(audit["duration"],50)
