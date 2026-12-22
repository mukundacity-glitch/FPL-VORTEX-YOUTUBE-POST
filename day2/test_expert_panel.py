import unittest
from datetime import datetime, timezone
from day2.expert_panel import parse_panel, shortlist, tier, SECTIONS

class ExpertPanelTests(unittest.TestCase):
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

    def test_no_fake_or_old_results(self):
        now,boot,panel=self.make(29)
        with self.assertRaises(ValueError):parse_panel(panel,boot,17,now=now)
        now,boot,panel=self.make()
        with self.assertRaises(ValueError):parse_panel(panel,boot,18,now=now)
        panel["HOLD"]["rows"].pop()
        with self.assertRaises(ValueError):shortlist(parse_panel(panel,boot,17,now=now))
