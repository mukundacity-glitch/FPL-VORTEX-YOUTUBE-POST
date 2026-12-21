import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from video_studio.master_script_editor import save_script, sync_script, LIMIT, SECRET


class MasterScriptEditorTests(unittest.TestCase):
    def test_save_and_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'studio' / 'script.txt'
            save_script(path, 'First draft')
            self.assertEqual(path.read_text(encoding='utf-8'), 'First draft')
            save_script(path, 'Second draft\nAnimation: reveal.')
            self.assertEqual(path.read_text(encoding='utf-8'), 'Second draft\nAnimation: reveal.')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_local_save_has_no_small_text_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'script.txt'
            text = 'x' * (LIMIT * 3)
            save_script(path, text)
            self.assertEqual(path.read_text(encoding='utf-8'), text)

    def test_private_sync_uses_stdin(self):
        calls = []
        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(returncode=0)
        sync_script('Private narration', run=fake_run)
        args, kwargs = calls[0]
        self.assertEqual(args[:4], ['gh', 'secret', 'set', SECRET])
        self.assertNotIn('Private narration', args)
        self.assertEqual(kwargs['input'], b'Private narration')
        self.assertTrue(kwargs['capture_output'])

    def test_invalid_and_oversize_sync(self):
        for text in ('', 'x' * (LIMIT + 1)):
            with self.assertRaises(ValueError):
                sync_script(text, run=lambda *a, **k: self.fail('Unexpected sync'))

    def test_failed_sync_does_not_claim_success(self):
        with self.assertRaises(RuntimeError):
            sync_script('Draft', run=lambda *a, **k: SimpleNamespace(returncode=1))
