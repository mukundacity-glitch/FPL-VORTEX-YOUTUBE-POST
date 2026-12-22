import unittest
from unittest.mock import patch
from day2.research_stories import research, story_variants, episode_stories, research_batch
from day2.test_decision_scripts import DecisionTests

class ResearchStoryTests(unittest.TestCase):
    def setUp(self):
        setup=DecisionTests(); setup.setUp()
        self.c,self.p=setup.c,setup.p
        self.c["next_projection"]["expected_minutes"]=89
        self.c["club_name"]="Test Club"
        self.c["upcoming"]=[{"gameweek":17+i,"matches":[{"opponent":"Test Opponent "+chr(65+i),"home":True,"fpl_fdr":2}]} for i in range(5)]
        self.c["live_sell_fields"]["scout_risks"]=[]
        self.c["live_sell_fields"]["yellow_cards"]=0
        self.p["last_appearance_totals"]["minutes"]=420

    def test_injury_reason_not_guessed(self):
        self.c["category"]="SELL"
        self.c["live_sell_fields"].update(status="i",news="Hamstring injury",chance_of_playing_next_round=25)
        note=research(self.c,self.p)
        v,k,choices=story_variants(self.c,self.p,note)
        self.assertEqual((v,k),("SELL","unavailable"))
        self.assertTrue(all("hamstring injury" in s for s in choices))
        self.assertTrue(note["search_required"])
        self.assertTrue(all("zero" not in s for s in choices))

    def test_no_guess_for_unexplained_absence(self):
        self.c["category"]="BUY"
        data={"history":{"16":[{"id":1,"stats":{"minutes":0,"starts":0}}]},
              "fixtures":[{"event":16,"team_h":3,"team_a":4}]}
        note=research(self.c,self.p,data,{"finished_gameweeks":[16]})
        self.assertEqual(note["reason_status"],"unconfirmed")
        self.assertIn(16,note["missed_gameweeks"])
        self.assertTrue(note["search_required"])
        self.assertNotIn("injury"," ".join(note["cause_of_zero_or_low_output"]))

    def test_blank_is_not_absence(self):
        data={"history":{"16":[{"id":1,"stats":{"minutes":0}}]},"fixtures":[]}
        note=research(self.c,self.p,data,{"finished_gameweeks":[16]})
        self.assertEqual(note["missed_gameweeks"],[])

    def test_unique_closings_and_limits(self):
        from copy import deepcopy
        cards=[]; profiles={}
        for i in range(1,31):
            c=deepcopy(self.c); p=deepcopy(self.p)
            c["player"]["id"]=i; p["spoken_name"]=f"Test Name {chr(65+i%26)} {chr(65+i//26)}"
            c["category"]=("BUY","SELL","HOLD")[(i-1)//10]
            cards.append(c); profiles[i]=p
        scripts=episode_stories(cards,profiles)
        self.assertEqual(len(scripts),30)
        self.assertEqual(len(set(scripts)),30)
        self.assertTrue(all("minus four" not in s for s in scripts))
        self.assertTrue(all(len(s.split())<=({"BUY":61,"SELL":35,"HOLD":22}[c["category"]]) for s,c in zip(scripts,cards)))
        self.assertEqual([c['narration_limit'] for c in cards],[30]*10+[18]*10+[12]*10)

    @patch("day2.research_stories.discover_news",return_value={"state":"unavailable","leads":[]})
    def test_search_failure_keeps_confirmed_data(self, mocked):
        self.c["live_sell_fields"]["status"]="i"
        notes=research_batch([self.c],{1:self.p},{"history":{}},{"finished_gameweeks":[]})
        self.assertEqual(notes[0]["search"]["state"],"unavailable")
        self.assertEqual(notes[0]["availability_state"],"i")
        self.assertTrue(notes[0]["search_required"])

if __name__=="__main__":unittest.main()
