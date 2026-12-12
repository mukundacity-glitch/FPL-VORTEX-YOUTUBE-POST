"""Day 1 restores the approved repository 1.png exactly."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/restore_day1_approved_logo.sh"

@unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "requires ffmpeg and ffprobe")
class Day1LogoRecoveryTests(unittest.TestCase):
    def test_original_logo_copied_without_modification(self):
        source = ROOT / "1.png"
        before = source.read_bytes()
        self.assertTrue(before.startswith(b"\x89PNG\r\n\x1a\n"))
        with tempfile.TemporaryDirectory() as tmp:
            logo = Path(tmp) / "elements/logo.png"
            logo.parent.mkdir()
            logo.write_bytes(b"obsolete logo")
            env = dict(os.environ, DAY1_LOGO_FILE=str(logo), DAY1_LOGO_SOURCE=str(source))
            result = subprocess.run(["bash",str(SCRIPT)],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(logo.read_bytes(),before)
            self.assertEqual(source.read_bytes(),before)

    def test_missing_or_corrupt_source_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            logo = Path(tmp) / "logo.png"
            source = Path(tmp) / "missing.png"
            env = dict(os.environ,DAY1_LOGO_FILE=str(logo),DAY1_LOGO_SOURCE=str(source))
            for corrupt in (False,True):
                if corrupt:
                    source.write_bytes(b"not a png")
                result = subprocess.run(["bash",str(SCRIPT)],env=env,capture_output=True,text=True)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(logo.exists())

    def test_workflow_uses_approved_logo_restore(self):
        workflow = (ROOT / ".github/workflows/day-1.yml").read_text()
        self.assertIn("bash scripts/restore_day1_approved_logo.sh",workflow)
        self.assertIn("test_day1_logo_restore.py",workflow)
