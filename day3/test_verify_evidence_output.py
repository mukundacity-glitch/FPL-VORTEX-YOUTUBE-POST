from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from day3.verify_evidence import OUTPUT_OWNER_MARKER, prepare_output


class PrepareOutputSafetyTests(unittest.TestCase):
    def test_fresh_empty_root_is_marked_and_managed_folders_are_recreated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "day3-output"
            root.mkdir()
            prepare_output(root)

            marker = root / OUTPUT_OWNER_MARKER
            self.assertTrue(marker.is_file())
            for folder in ("MP4", "MP3", "SLIDE", "DATA"):
                self.assertTrue((root / folder).is_dir())

            stale = root / "DATA" / "old-report.json"
            stale.write_text("stale", encoding="utf-8")
            unrelated = root / "operator-notes.txt"
            unrelated.write_text("keep", encoding="utf-8")
            prepare_output(root)

            self.assertFalse(stale.exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            self.assertTrue(marker.is_file())

    def test_nonempty_unowned_root_is_rejected_without_deleting_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "existing-output"
            (root / "DATA").mkdir(parents=True)
            important = root / "DATA" / "research.csv"
            important.write_text("do not delete", encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "without its ownership marker"):
                prepare_output(root)

            self.assertEqual(important.read_text(encoding="utf-8"), "do not delete")
            self.assertFalse((root / OUTPUT_OWNER_MARKER).exists())

    def test_symlink_output_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            target = base / "valuable-data"
            target.mkdir()
            (target / "keep.txt").write_text("keep", encoding="utf-8")
            link = base / "day3-link"
            link.symlink_to(target, target_is_directory=True)

            with self.assertRaisesRegex(RuntimeError, "symlink"):
                prepare_output(link)

            self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
