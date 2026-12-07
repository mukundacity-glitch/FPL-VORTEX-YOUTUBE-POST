"""The unavailable optional lineup feed must not abort verified GW modelling."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from day3.evidence_pipeline import patch_omit_unverified_lineup_reads, patch_optional_lineup_refresh

REFRESH_CONTRACT = '''optional_missing = []
failed_retained = []
def refresh(dest, optional):
    try:
        return fetch()
    except Exception as exc:
        if _local_has_real_data(dest):
            failed_retained.append(str(dest))
            return "retained"
        if optional:
            optional_missing.append((str(dest), f"{type(exc).__name__}: {exc}"))
            print(
                f"  ⚠️ OPTIONAL {dest.relative_to(DRIVE_ROOT)} "
                f"(not published or unavailable; no local lineup data)"
            )
            return "optional_missing"
        raise exc
'''

READ_CONTRACT = '''def read(gw_dir):
            lu = _vx_phase10_read_csv(gw_dir / "lineups.csv")
            return lu
def inventory(candidates):
        files = []
        for path in candidates:
            try:
                st = path.stat()
            except OSError:
                continue
            files.append(path)
        return files
'''


class OptionalLineupTests(unittest.TestCase):
    def test_404_with_restored_lineup_omits_only_the_optional_file(self):
        def not_found():
            raise FileNotFoundError("404")
        with TemporaryDirectory() as d:
            root = Path(d)
            lineup = root / "lineups.csv"
            lineup.write_text("player_id,match_id\n1,2\n")
            required = root / "matches.csv"
            required.write_text("id,home\n3,4\n")
            class Frames:
                DataFrame = list
            ns = {"DRIVE_ROOT": root, "fetch": not_found, "_local_has_real_data": Path.exists,
                  "pd": Frames, "_vx_phase10_read_csv": Path.read_text, "print": lambda *_: None}
            exec(REFRESH_CONTRACT, ns)
            self.assertEqual(ns["refresh"](lineup, True), "retained")  # before fix
            exec(patch_optional_lineup_refresh(REFRESH_CONTRACT), ns)
            self.assertEqual(ns["refresh"](lineup, True), "optional_missing")
            self.assertEqual(ns["failed_retained"], [])
            self.assertTrue(lineup.is_file())  # no edit/delete to restored or Drive file
            self.assertEqual(ns["refresh"](required, False), "retained")
            self.assertEqual(ns["failed_retained"], [str(required)])
            exec(patch_omit_unverified_lineup_reads(READ_CONTRACT), ns)
            self.assertEqual(ns["read"](root), [])
            self.assertEqual(ns["inventory"]([lineup, required]), [required])

            # A genuinely fresh lineup elsewhere remains available.
            another = root / "old-season"
            another.mkdir()
            pasted = another / "lineups.csv"
            pasted.write_text("player_id,match_id\n4,5\n")
            self.assertTrue(ns["read"](another))
            self.assertEqual(ns["inventory"]([pasted, required]), [pasted, required])
