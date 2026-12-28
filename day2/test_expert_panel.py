import unittest
from datetime import datetime, timezone
from day2.expert_panel import parse_panel, shortlist, tier, SECTIONS
from unittest.mock import patch

class ExpertPanelTests(unittest.TestCase):
    def test_live_collector_uses_current_roster_without_historical_archive_dependency(self):
        from day2 import verify_expert_live
        boot={'events':[{'id':18,'is_next':True,'finished':False}]}
        ev={'reported_experts':54}
        with patch.object(verify_expert_live,'fetch',return_value=boot) as fetch, \
             patch.object(verify_expert_live,'collect',return_value={}), \
             patch.object(verify_expert_live,'parse_panel',return_value=ev) as parse, \
             patch.object(verify_expert_live,'shortlist',return_value=[(i,'BUY') for i in range(30)]):
            verify_expert_live.main()
            fetch.assert_called_once_with('bootstrap-static/')
            parse.assert_called_once_with({},boot,18)
        boot['events'][0]['finished']=True
        with patch.object(verify_expert_live,'fetch',return_value=boot):
            with self.assertRaisesRegex(ValueError,'unresolved'):
                verify_expert_live.main()

    def test_live_collector_proves_negative_release_guard_without_masking_other_failures(self):
        from day2 import verify_expert_live
        boot={'events':[{'id':18,'is_next':True,'finished':False}]}
        panel={s:{'count':'Calls from 12 experts'} for s in SECTIONS}
        with patch.object(verify_expert_live,'fetch',return_value=boot), \
             patch.object(verify_expert_live,'collect',return_value=panel), \
             patch.object(verify_expert_live,'parse_panel',side_effect=ValueError('Under 30 current reported experts; no release')), \
             patch.object(verify_expert_live,'shortlist') as shortlist:
            verify_expert_live.main()
            shortlist.assert_not_called()
        with patch.object(verify_expert_live,'fetch',return_value=boot), \
             patch.object(verify_expert_live,'collect',return_value=panel), \
             patch.object(verify_expert_live,'parse_panel',side_effect=ValueError('Expert panel belongs to a different Gameweek')):
            with self.assertRaisesRegex(ValueError,'different Gameweek'):
                verify_expert_live.main()

    def make(self, n=54):
        now=datetime(2026,12,22,tzinfo=timezone.utc)
        boot={"teams":[{"id":1,"short_name":"AAA"}],"element_types":[{"id":1,"singular_name_short":"MID"}],"elements":[]}
        panel={}
        for k,s in enumerate(SECTIONS):
            rows=[]
            for i in range(10):
                pid=10*k+i+1
                boot["elements"].append({"id":pid,"web_name":f"Test{pid}","team":1,"element_type":1})
                rows.append({"text":f"Test{pid}\nAAA · MID · £5.0m","labels":["3 experts, 1 firm, 2 conditional"]})
            panel[s]={"heading":"GW17 transfer calls","time":now.isoformat(),"count":f"Calls from {n} experts","rows":rows}
        return now,boot,panel

    def test_fallback(self):
        self.assertEqual([tier(n) for n in (102,88,79,61,54,45,30,29)],[100,80,70,60,50,40,30,None])
        now,boot,panel=self.make()
        ev=parse_panel(panel,boot,17,now=now)
        chosen=shortlist(ev)
        self.assertEqual(len(set(p for p,_ in chosen)),30)
        self.assertEqual([s for _,s in chosen],["BUY"]*10+["SELL"]*10+["HOLD"]*10)

    def test_visible_support_caption_and_legacy_aria_bind_the_same_thirty_players(self):
        now,boot,panel=self.make()
        expected=shortlist(parse_panel(panel,boot,17,now=now))
        for section in panel.values():
            for row in section['rows']:
                row['text']+='\n, 3 experts, 1 firm, 2 conditional'
                row['labels']=['FPL: 75% chance of playing']
        self.assertEqual(shortlist(parse_panel(panel,boot,17,now=now)),expected)

    def test_conflicting_or_invalid_visible_support_counts_are_rejected(self):
        now,boot,panel=self.make()
        row=panel['BUY']['rows'][0]
        row['text']+='\n, 4 experts, 2 firm, 2 conditional'
        with self.assertRaisesRegex(ValueError,'Changed expert row schema'):
            parse_panel(panel,boot,17,now=now)
        row['labels']=[]
        row['text']=row['text'].replace('4 experts, 2 firm, 2 conditional','4 experts, 1 firm, 2 conditional')
        with self.assertRaisesRegex(ValueError,'Invalid aggregate expert counts'):
            parse_panel(panel,boot,17,now=now)

    def test_no_fake_or_old_results(self):
        now,boot,panel=self.make(29)
        with self.assertRaises(ValueError):parse_panel(panel,boot,17,now=now)
        now,boot,panel=self.make()
        with self.assertRaises(ValueError):parse_panel(panel,boot,18,now=now)
        panel["HOLD"]["rows"].pop()
        with self.assertRaises(ValueError):shortlist(parse_panel(panel,boot,17,now=now))
