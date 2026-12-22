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
                    c={"id":pid,"name":text,"category":category,"verdict":category,"narration_limit":{"SELL":18,"HOLD":12}.get(category),"narration":text,
                       "audio":{"voice":VOICE,"settings":PROFILE,"duration":10.0,"script_sha256":hashlib.sha256(text.encode()).hexdigest(),"audio_sha256":sha(audio)}}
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

class FirstBuyTemplateTests(unittest.TestCase):
    def test_only_requested_ranked_buys_replace_existing_narration(self):
        from unittest.mock import patch
        from day2.card_episode import episode_scripts
        cards=[{"player":{"id":i+1},"category":s} for i,s in enumerate(["BUY"]*10+["SELL"]*10+["HOLD"]*10)]
        profiles={i+1:{"player_id":i+1} for i in range(30)}
        with patch("day2.card_episode.first_buy_script",return_value="new opener") as new, patch("day2.card_episode.ranked_buy_script",side_effect=lambda c,p,r:f"new buy {r}") as ranked, patch("day2.card_episode.sale_variants",side_effect=lambda c,p,r:({"verdict":"SELL","kind":"test"},[f"sell {r}"])) as sell, patch("day2.card_episode.hold_variants",side_effect=lambda c,p,r:({"verdict":"HOLD","kind":"test"},[f"hold {r}"])) as hold:
            result=episode_scripts(cards,profiles)
        self.assertEqual(result,["new opener"]+[f"new buy {i}" for i in range(2,11)]+[f"sell {i}" for i in range(1,11)]+[f"hold {i}" for i in range(1,11)])
        new.assert_called_once_with(cards[0],profiles[1])
        self.assertEqual(ranked.call_count,9)
        self.assertEqual(sell.call_count,10)
        self.assertEqual(hold.call_count,10)

    def test_fixture_first_template_all_fields_are_evidence(self):
        from day2.card_episode import first_buy_script
        c={"category":"BUY","position_name":"Forward","next_gameweek":19,
           "upcoming":[{"gameweek":i+19,"matches":[{"opponent":name,"home":i%2==0}]} for i,name in enumerate(["Alpha","Beta","Gamma","Delta","Epsilon"])],
           "next_projection":{"gameweek_expected_points":7.3,"expected_minutes":72},"next_five_xpts":31.2}
        p={"spoken_name":"Test Player","price_m":6.4,"ownership_pct":12.1,"settled_totals":{"total_points":92},
           "last_appearances":[{} for _ in range(5)],"last_appearance_totals":{"total_points":34,"expected_goal_involvements":4.5,"minutes":410,"starts":5}}
        s=first_buy_script(c,p)
        self.assertTrue(s.startswith("Over the next five gameweeks, the fixtures are Alpha at home, Beta away, Gamma at home, Delta away, and Epsilon at home."))
        self.assertIn("Test Player is the one I'd look at, at six point four million.",s)
        self.assertIn("ninety two points",s)
        self.assertIn("thirty four points, with four point five expected goal involvements",s)
        self.assertIn("seventy two minutes in gameweek nineteen",s)
        self.assertTrue(s.endswith("If it's a sideways move that costs you a four-point hit, save it."))
        c["upcoming"][0]["matches"]=[]
        self.assertIn("a blank in gameweek nineteen",first_buy_script(c,p))

    def test_first_buy_actual_word_boundaries_keep_other_cues_unchanged(self):
        from day2.card_audio import cues
        text="Over the next five gameweeks If you're after a forward He's on points Over his last five He's played minutes I'm projecting points The plan is simple"
        words=[{"text":w,"start":i*0.2,"end":i*0.2+0.1} for i,w in enumerate(text.split())]
        result=cues(words,10.0)
        self.assertEqual([r["panel"] for r in result],["fixtures","portrait","season","chart","season","fixtures","portrait"])
        other=[{"text":w,"start":i*.2,"end":i*.2+.1} for i,w in enumerate("He earned points He played minutes Next up I project I'd buy".split())]
        self.assertEqual([r["panel"] for r in cues(other,5)],["chart","season","fixtures","fixtures","portrait"])
