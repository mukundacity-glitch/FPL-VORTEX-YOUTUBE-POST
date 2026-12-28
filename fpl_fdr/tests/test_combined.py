import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from PIL import Image
from fpl_fdr.combined import fdr, notebook_files, STEMS


class CombinedTests(unittest.TestCase):
    def test_pairs_and_evidence(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for stem in STEMS:
                Image.new("RGB", (1, 1)).save(root/(stem+".png"))
                (root/(stem+"-caption.txt")).write_text("caption")
            for name in ("FPL-FDR.xlsx","FPL-FDR.html","state.json"):
                (root/name).write_text("content")
            drive = Mock(root="shared")
            drive.folder.return_value = "internal"
            drive.upload.side_effect = lambda parent, path: {"name": path.name}
            summary = dict(market_board_covered=10, market_board_scheduled=10)
            fdr(drive,root,"2026-27",root/"state.json",summary)
            names = {c.args[1].name for c in drive.upload.call_args_list if c.args[0]=="shared"}
            self.assertEqual(len(names),18)
            self.assertIn("5.market-intelligence.png",names)
            self.assertIn("5.market-intelligence.txt",names)
            with patch("xg_reports.run.validate_report") as validate:
                extra = notebook_files(root)
                self.assertEqual(validate.call_count,8)
            self.assertEqual(len(extra),16)
            for ext in (".png",".txt"):
                self.assertEqual({int(n.split(".")[0]) for n in names.union(extra) if n.endswith(ext)},set(range(1,17)))
