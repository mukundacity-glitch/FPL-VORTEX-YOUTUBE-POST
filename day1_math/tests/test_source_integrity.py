import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]

class SourceIntegrityTests(unittest.TestCase):
    def test_pinned_source_blobs(self):
        manifest = json.loads((ROOT / "day1_math/SOURCE_MANIFEST.json").read_text())
        self.assertFalse(manifest["production_enabled"])
        for row in manifest["files"]:
            raw = (ROOT / row["local_path"]).read_bytes()
            actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            self.assertEqual(actual, row.get("local_blob", row["source_blob"]), row["local_path"])
