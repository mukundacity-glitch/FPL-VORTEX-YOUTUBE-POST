import unittest
from day2.story_takeaways import grouped_takeaways, prepare_takeaways, TakeawayCard, _safe_buy

def card(pid, position, verdict, price, xp, minutes=90, reason="baseline"):
    return {"player":{"id":pid,"element_type":{"Goalkeeper":1,"Defender":2,"Midfielder":3,"Forward":4}[position]},
            "category":verdict if verdict!="WATCH" else "BUY","decision_verdict":verdict,"decision_kind":reason,
            "display_name":f"Player {pid}","club_name":"Test Club","portrait":f"p{pid}.png","crest":"c.png",
            "price_m":price,"position_name":position,"next_five_xpts":xp,
            "next_projection":{"expected_minutes":minutes,"gameweek_expected_points":xp/5},
            "research_note":{"name":f"Player {pid}","facts":{"avg_fdr":2,"last5_xgi":1}}}

class StoryTakeawayTests(unittest.TestCase):
    def test_position_comparison_and_picks(self):
        cards=[card(1,"Goalkeeper","HOLD",4,24),card(2,"Defender","BUY",5,23),
               card(3,"Defender","BUY",4.5,20),card(4,"Defender","WATCH",4,40,50,"minutes"),
               card(5,"Defender","SELL",6,12,80,"fixtures"),card(6,"Forward","BUY",8,30),
               card(7,"Midfielder","BUY",6,26)]
        scenes=prepare_takeaways(cards,17,"2026-27")
        self.assertEqual([s["position"] for s in scenes],["Goalkeeper","Defender","Midfielder","Forward"])
        self.assertEqual(scenes[0]["winner_id"],1)
        self.assertIn("no confirmed buy",scenes[0]["script_variants"][0])
        defender=scenes[1]
        self.assertEqual(defender["winner_id"],2)
        self.assertEqual([r["id"] for r in defender["rows"]],[2,3,5])
        self.assertEqual(len(defender["all_players"]),4)
        self.assertEqual(defender["rows"][0]["portrait"],"p2.png")
        self.assertIn("saves zero point five million",defender["script_variants"][0])
        self.assertIn("tough fixture run",defender["script_variants"][0])
        self.assertEqual(defender["limit"],25)

    def test_no_watch_recommended(self):
        c=card(6,"Forward","WATCH",7,30,65,"minutes")
        group=grouped_takeaways([c])[0]
        self.assertIsNone(group["winner_id"])
        self.assertIn("no confirmed buy or hold",group["script_variants"][0])

if __name__=="__main__":unittest.main()
