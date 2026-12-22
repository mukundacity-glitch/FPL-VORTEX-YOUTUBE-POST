import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json, hashlib
from day2.card_audio import sha
from day2.release_contract import verify_current_scene_package
from day2.voice import VOICE, PROFILE
from day2.youtube import _render_metadata

class CardReleaseTests(unittest.TestCase):
    def test_actual_program_and_thirty_ordered_narrations_bound(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            for d in ("Data","MP4","MP3"):(root/d).mkdir()
            program=root/"MP4/FPL_VORTEX_DAY2_FINAL.mp4";program.write_bytes(b"unit test only")
            cards=[];actions={}
            for category in ("BUY","SELL","HOLD"):
                actions[category]=[]
                for _ in range(10):
                    i=len(cards); pid=i+1; text=f"Unit test player {pid}"
                    audio=root/"MP3"/f"card-{i:02d}.mp3"; audio.write_bytes(text.encode())
                    c={"id":pid,"name":text,"category":category,"narration":text,
                       "audio":{"voice":VOICE,"settings":PROFILE,"script_sha256":hashlib.sha256(text.encode()).hexdigest(),"audio_sha256":sha(audio)}}
                    cards.append(c);actions[category].append({"id":pid,"name":text})
            data={"schema":"day2-buy-sell-hold-v1","gameweek":17,"source_experts":54,"program_sha256":sha(program),
                  "hub_sha256":"a"*64,"forecast_sha256":"b"*64,"forecast_model":"test","cards":cards,
                  "scene_06_traps_blueprint":{"title":"BUY / SELL / HOLD","target_gw":17,"transfer_board":{"gw":17,"actions":actions}}}
            path=root/"Data"/"scene_data.json";path.write_text(json.dumps(data))
            context=verify_current_scene_package(root)
            config=json.loads(Path("day2/metadata.json").read_text())
            result=_render_metadata(config,"2026-12-22",scene_context=context)
            self.assertIn("BUY, SELL & HOLD",result["title"])
            self.assertNotIn("Rank Pressure",result["description"])
            self.assertEqual(result["recommended_visibility"],"Private")
            cards[0]["narration"]="changed"
            path.write_text(json.dumps(data))
            with self.assertRaises(RuntimeError):verify_current_scene_package(root)
