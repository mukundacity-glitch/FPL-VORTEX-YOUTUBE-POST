import unittest
from copy import deepcopy
from day2.zero_stats import recent_line, reason, qualitative_news, ordinal, return_note
from day2.card_episode import ranked_buy_script, first_buy_script

class ZeroStatTests(unittest.TestCase):
    def setUp(self):
        self.c={"category":"BUY","player":{"id":9,"code":20,"team":3},"position_name":"Forward","next_gameweek":17,
                "next_projection":{"expected_minutes":68,"gameweek_expected_points":5.2,"start_any_probability":.8},
                "next_five_xpts":25.4,"upcoming":[{"gameweek":g,"matches":[{"opponent":f"Club {g}","home":g%2==0}]} for g in range(17,22)]}
        self.p={"spoken_name":"Test Player","price_m":6.4,"ownership_pct":3.8,"squad_status":"a","availability_flag_pct":100,
                "settled_totals":{"total_points":42,"expected_goal_involvements":3.2,"minutes":540},
                "last_appearances":[{"starts":1} for _ in range(5)],"last_appearance_totals":{"total_points":20,"expected_goal_involvements":2.1,"minutes":400,"starts":5}}

    def test_zero_each_field_uses_season_not_unsupported_cause(self):
        for field in ("total_points","expected_goal_involvements","minutes","starts"):
            for val in (0,None,""):
                p=deepcopy(self.p);p["last_appearance_totals"][field]=val
                line=recent_line(self.c,p)
                self.assertIn("Across the full season he has 42 points and 3.2 expected goal involvements.",line)
                self.assertNotIn(" 0 ",line)
                self.assertNotIn("zero",line)
                self.assertNotIn("Over his last",line)
        p=deepcopy(self.p);p["last_appearance_totals"]["expected_goal_involvements"]=0
        self.assertNotIn("very little game time",recent_line(self.c,p))

    def test_reason_order_and_verified_minute(self):
        p=deepcopy(self.p);p["last_appearance_totals"].update(minutes=21,starts=0)
        p["last_appearances"]=[{"starts":0,"substitution_minute":69}]
        c=deepcopy(self.c);c["availability_evidence"]={"news":"Back from injury","status":"a"}
        self.assertIn("only just back from injury",reason(c,p))
        c["availability_evidence"]={}
        self.assertIn("sixty ninth minute",reason(c,p))
        p["last_appearances"]=[{"starts":0}]
        self.assertNotIn("minute",reason(c,p).removesuffix("minutes."))
        self.assertIn("coming off the bench",reason(c,p))
        self.assertEqual(ordinal(60),"sixtieth")

    def test_suspension_not_invented_and_news_identity(self):
        p=deepcopy(self.p);p["last_appearance_totals"].update(minutes=0,starts=0);p["last_appearances"]=[]
        c=deepcopy(self.c);c["availability_evidence"]={"news":"Missed recent games through suspension","status":"a"}
        self.assertIn("missed recent games through suspension",reason(c,p))
        self.assertEqual(qualitative_news(c,{"id":9,"code":99,"team":3,"news":"injury"}),{})
        self.assertEqual(qualitative_news(c,{"id":9,"code":20,"team":3,"news":"injury","status":"d","now_cost":70})["news"],"injury")

    def test_no_fallback_on_complete_data(self):
        line=recent_line(self.c,self.p)
        self.assertEqual(line,"Over his last 5 completed games he's scored 20 points, with 2.1 expected goal involvements, across 400 minutes and 5 starts.")
        self.assertNotIn("Across the full season",line)
        self.assertIn("delivered",recent_line(self.c,self.p,"delivered"))

    def test_buy5_minutes_and_other_rank_closings(self):
        self.assertIn("may be taken off early",ranked_buy_script(self.c,self.p,5))
        self.assertIn("That's a real edge",ranked_buy_script(self.c,self.p,5))
        self.c["next_projection"]["expected_minutes"]=70
        self.assertIn("the role looks solid",ranked_buy_script(self.c,self.p,5))
        self.assertIn("make the move",ranked_buy_script(self.c,self.p,2))
        self.assertTrue(ranked_buy_script(self.c,self.p,3).endswith("hold."))
        self.assertIn("wait until team news",ranked_buy_script(self.c,self.p,4))
        p=deepcopy(self.p);p["last_appearance_totals"]["expected_goal_involvements"]=0
        self.assertNotIn("zero expected goal involvements",first_buy_script(self.c,p))

    def test_later_buys_variations_and_closing_logic(self):
        scripts=[ranked_buy_script(self.c,self.p,i) for i in range(6,11)]
        self.assertEqual(len(set(scripts)),5)
        for s,part in zip(scripts,["worth a serious look","My pick at","I'm backing","a smart buy","The standout"]):
            self.assertIn(part,s)
            self.assertIn("sixty eight",s)
            self.assertIn("minutes",s)
            self.assertIn("Test Player",s)
        self.p["squad_status"]="d"
        for i in range(6,11):
            self.assertTrue(any(x in ranked_buy_script(self.c,self.p,i) for x in ("team news","availability")))
        self.c["next_projection"]["expected_minutes"]=71
        self.assertIn("the role looks solid",ranked_buy_script(self.c,self.p,6))
        self.p["ownership_pct"]=40
        self.assertNotIn("only forty",ranked_buy_script(self.c,self.p,7))
