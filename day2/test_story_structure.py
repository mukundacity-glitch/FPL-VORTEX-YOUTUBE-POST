import unittest
from day2.story_structure import structure, editorial_cues
from day2.story_takeaways import prepare_takeaways
from day2.test_story_takeaways import card

class StoryStructureTests(unittest.TestCase):
    def test_actual_differential_and_compare(self):
        cards=[card(1,"Defender","BUY",5,25),card(2,"Defender","BUY",4.5,22),
               card(3,"Forward","HOLD",8,30)]
        cards[0]["ownership_pct"]=8.3;cards[1]["ownership_pct"]=12
        manifest={"next_gameweek":17,"season":"2026-27",
                  "target_deadline":"2026-12-26T11:00:00Z",
                  "source_snapshot_at":"2026-12-22T14:12:54Z"}
        opening,close=structure(cards,manifest,prepare_takeaways(cards,17,"2026-27"))
        self.assertEqual([x["scene_type"] for x in opening],["hook","deadline"])
        self.assertIn("eight point three percent own him",opening[0]["script_variants"][0])
        self.assertEqual(opening[0]["limit"],8)
        self.assertEqual(opening[1]["limit"],6)
        self.assertEqual([x["id"] for x in close["rows"]],[1,2])
        self.assertIn("£0.5m less at list prices",close["condition"])
        self.assertIn("or",close["script_variants"][0])
        self.assertIn("data_time",close)
        self.assertEqual(close["limit"],8)

    def test_no_false_buy_or_low_ownership(self):
        c=card(2,"Defender","WATCH",4,22,55,"minutes"); c["ownership_pct"]=2
        opening,close=structure([c],{"next_gameweek":17,"season":"2026-27"},[])
        self.assertIn("CHECK THE OFFICIAL DEADLINE",opening[1]["headline"])
        self.assertIn("No confirmed buy",close["action"])
        self.assertNotIn("differential",opening[0]["script_variants"][0])

    def test_actual_word_boundaries(self):
        words=[{"text":w,"start":i*.3,"end":i*.3+.2} for i,w in enumerate("He's started four of his last five. The forecast looks strong.".split())]
        cues=editorial_cues({"words":words,"duration":3.8})
        self.assertTrue(cues)
        self.assertEqual(cues[0]["panel"],"chart")
        self.assertEqual(cues[-1]["panel"],"fixtures")
        self.assertLessEqual(cues[-1]["end"],3.8)

if __name__=="__main__":unittest.main()
