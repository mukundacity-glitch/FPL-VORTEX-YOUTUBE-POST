import unittest
from copy import deepcopy
from day2.decision_scripts import sell_decision,hold_decision,facts,live_fields,sale_variants,hold_variants,word_count,last_three

class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.f={"status":"a","chance":100,"news":"","avg_fdr":2.8,"form":5.0,"ep_next":5.0,
                "last3_starts":3,"last3_minutes":270,"last5_starts":5,"last5_ga":3,"last5_xgi":3.5,
                "yellow_risk":False,"cost_change":0,"price_percent":0,"ownership":15,"gw_points":5.1,"next5_xpts":25.0}
        self.c={"category":"SELL","player":{"id":1,"code":2,"team":3,"status":"a","yellow_cards":4,"scout_risks":[{"property":"suspension_risk","notes":"next booking brings a suspension"}]},"position_name":"Midfielder",
                "next_gameweek":17,"upcoming":[{"matches":[{"opponent":str(i),"home":True,"fpl_fdr":2}]} for i in range(5)],
                "next_projection":{"gameweek_expected_points":5.1},"next_five_xpts":25,"last_three":{"starts":3,"minutes":270,"total_points":15},
                "live_sell_fields":{"status":"a","chance_of_playing_next_round":100,"form":"5.0","ep_next":"5.0","yellow_cards":4,
                "scout_risks":[{"property":"suspension_risk","notes":"This player currently has 4 Premier League yellow cards and will face a 1-match suspension on receiving their next."}]}}
        self.p={"spoken_name":"Test Player","price_m":6.5,"ownership_pct":15,"squad_status":"a","availability_flag_pct":100,
                "last_appearances":[{}]*5,"last_appearance_totals":{"starts":5,"goals_scored":2,"assists":1,"expected_goal_involvements":3.5}}
    def test_sell_priority(self):
        for change,kind,verdict in [
          ({"status":"i","last3_starts":0,"last3_minutes":0},"unavailable","SELL"),
          ({"last3_starts":0,"last3_minutes":25},"minutes","SELL"),
          ({"avg_fdr":4,"ep_next":3,"form":2},"fixtures","SELL"),
          ({"form":2,"ep_next":3},"form","SELL"),
          ({"last5_ga":6,"last5_xgi":3},"overperformance","SELL"),
          ({"yellow_risk":True},"yellow","WATCH"),
          ({"chance":75},"doubt","WATCH"),
          ({}, "baseline","HOLD")]:
            f={**self.f,**change};r=sell_decision(f);self.assertEqual((r["kind"],r["verdict"]),(kind,verdict))
        self.assertEqual(sell_decision({**self.f,"status":"i"},{"hit_points":4,"replacement_next5_xpts":28})["kind"],"hit")
        self.assertIn("75 percent chance of playing",sell_decision({**self.f,"chance":75})["reason"])

    def test_confirmed_hold_order_and_nulls(self):
        self.assertEqual(hold_decision(self.f)["kind"],"role")
        self.assertEqual(hold_decision({**self.f,"last5_starts":3})["kind"],"fixtures")
        self.assertEqual(hold_decision({**self.f,"last5_starts":3,"avg_fdr":3.4})["kind"],"underlying")
        self.assertEqual(hold_decision({**self.f,"last5_starts":3,"avg_fdr":3.4,"last5_xgi":2})["kind"],"form")
        self.assertEqual(hold_decision({**self.f,"chance":75})["verdict"],"WATCH")
        self.assertEqual(hold_decision({**self.f,"status":"i"})["verdict"],"SELL")
        self.assertEqual(hold_decision({**self.f,"form":None})["verdict"],"WATCH")

    def test_actual_scout_shape_and_no_guesses(self):
        self.assertTrue(facts(self.c,self.p)["yellow_risk"])
        self.c["player"]["scout_risks"]=[]
        self.assertFalse(facts(self.c,self.p)["yellow_risk"])
        self.assertEqual(live_fields(self.c,{"id":1,"code":99,"team":3,"ep_next":8}),{})
        self.assertEqual(last_three({"history":{}},{"finished_gameweeks":[1,2,3]},1),{})

    def test_all_ranked_templates_variation_and_budget(self):
        sells=[sale_variants(self.c,self.p,i)[1][0] for i in range(1,11)]
        self.assertEqual(len(set(sells)),10)
        self.assertTrue(all(word_count(s)<=44 for s in sells))
        self.c["category"]="HOLD"
        holds=[hold_variants(self.c,self.p,i)[1][0] for i in range(1,11)]
        self.assertEqual(len(set(holds)),10)
        self.assertTrue(all(word_count(s)<=28 for s in holds))
