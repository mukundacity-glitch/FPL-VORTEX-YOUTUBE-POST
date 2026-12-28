import json
import unittest
from xg_reports.match_ledger import SOURCE


class LedgerTests(unittest.TestCase):
    def test_match_totals(self):
        data = json.loads(SOURCE.read_text())
        for home, xg in ((True,.55),(False,1.33)):
            group = {p["code"]:p for p in data["players"] if p["home"] == home}
            shots = [s for s in data["shots"] if s["code"] in group]
            self.assertEqual(sum(p["minutes_played"] for p in group.values()),990)
            self.assertEqual(sum(p["start_min"]==0 for p in group.values()),11)
            self.assertEqual(round(sum(s["xg"] for s in shots),2),xg)
            self.assertEqual(sum(s["outcome"]=="Goal" for s in shots),1)
