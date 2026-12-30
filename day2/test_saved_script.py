"""Private saved-script lifecycle; all remote writes and production work are mocked."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from day2 import saved_script, script_video
from day2.script_video import Bad
from day2.test_script_video import sample


class SavedScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.output = self.root / 'script.txt'

    def prepare(self, fresh='', saved='', token='test-save-token', run_id=None):
        return saved_script.prepare(fresh, saved, token=token,
                                    repository='example/owner-repo', output=self.output, run_id=run_id)

    def test_preinstall_script_entrypoint_uses_only_standard_library(self):
        # Production saves the paste BEFORE installing media dependencies.
        result = subprocess.run(
            [sys.executable, '-S', '-m', 'day2.saved_script', '--help'],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--output', result.stdout)

    def test_new_paste_blank_reuse_and_replacement_lifecycle(self):
        remote = {'script': ''}

        def save(args, **kwargs):
            self.assertEqual(args, ['gh', 'secret', 'set', 'DAY2_SAVED_SCRIPT', '--repo', 'example/owner-repo'])
            remote['script'] = kwargs['input'].decode('utf-8')
            self.assertEqual(kwargs['env']['GH_TOKEN'], 'test-save-token')
            self.assertTrue(kwargs['capture_output'])
            return Mock(returncode=0)

        first, replacement = sample(), sample().replace('yesIF', 'updated narrationIF')
        with patch.object(saved_script.subprocess, 'run', side_effect=save) as writer, redirect_stdout(io.StringIO()):
            self.prepare(first)
            self.assertEqual(self.output.read_text(), first)
            self.prepare(' \n ', remote['script'], token='')
            self.assertEqual(self.output.read_text(), first)
            self.prepare(replacement, remote['script'])
            self.prepare('', remote['script'], token='')
            self.assertEqual(self.output.read_text(), replacement)
        self.assertEqual(writer.call_count, 2)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
        self.assertEqual(list(self.root.iterdir()), [self.output])

    def test_missing_or_invalid_input_does_not_replace_saved_script(self):
        with patch.object(saved_script.subprocess, 'run') as writer:
            for text, old in (('', ''), ('not a full script', sample()),
                              (sample().replace('## 3.', '## 2.'), sample())):
                with self.subTest(text=text[:20]), self.assertRaises(Bad):
                    self.prepare(text, old)
            writer.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_oversized_unicode_script_stops_before_remote_write(self):
        text = sample() + 'é' * (saved_script.LIMIT // 2)
        with patch.object(saved_script.subprocess, 'run') as writer, self.assertRaisesRegex(Bad, '48 KB'):
            self.prepare(text, sample())
        writer.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_unavailable_broken_or_wrong_section_placeholders_do_not_replace_saved_text(self):
        variants = [sample().replace('{name}', '{never_available}'),
                    sample().replace('{name}', '{name'),
                    sample().replace('{gw}', '{name}'),
                    sample().replace('{gw}', '{buy_5}')]
        for text in variants:
            with self.subTest(text=text[:20]), patch.object(saved_script.subprocess, 'run') as writer, \
                    self.assertRaisesRegex(Bad, 'placeholder'):
                self.prepare(text, sample())
            writer.assert_not_called()
            self.assertFalse(self.output.exists())

    def test_save_failure_or_missing_token_stops_before_render_input_is_staged(self):
        failures = [Mock(returncode=1), OSError('private transport details'),
                    subprocess.TimeoutExpired(['gh'], 60, output=b'private transcript')]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                kwargs = {'side_effect': failure} if isinstance(failure, Exception) else {'return_value': failure}
                with patch.object(saved_script.subprocess, 'run', **kwargs), self.assertRaises(Bad) as caught:
                    self.prepare(sample())
                self.assertNotIn('private transcript', str(caught.exception))
                self.assertNotIn('private transport', str(caught.exception))
                self.assertFalse(self.output.exists())
        with patch.object(saved_script.subprocess, 'run') as writer, self.assertRaisesRegex(Bad, 'missing'):
            self.prepare(sample(), token='')
        writer.assert_not_called()

    def test_helper_consumes_credentials_without_logging_script_or_token(self):
        event = self.root / 'event.json'
        event.write_text(json.dumps({'inputs': {'paste': sample()}}))
        logs = io.StringIO()
        env = {'GITHUB_EVENT_PATH': str(event), 'GITHUB_REPOSITORY': 'example/owner-repo',
               'DAY2_SAVED_SCRIPT': 'previous-private-value', 'DAY2_SCRIPT_SAVE_TOKEN': 'test-save-token'}
        with patch.dict(os.environ, env), patch('sys.argv', ['saved_script', '--output', str(self.output)]), \
                patch.object(saved_script.subprocess, 'run', return_value=Mock(returncode=0)) as writer, \
                redirect_stdout(logs), redirect_stderr(logs):
            saved_script.main()
            self.assertNotIn('DAY2_SCRIPT_SAVE_TOKEN', os.environ)
            self.assertNotIn('DAY2_SAVED_SCRIPT', os.environ)
        self.assertNotIn(sample(), logs.getvalue())
        self.assertNotIn('test-save-token', logs.getvalue())
        self.assertNotIn('previous-private-value', logs.getvalue())
        self.assertNotIn(sample(), ' '.join(writer.call_args.args[0]))

    def test_blank_production_run_checks_secret_snapshot_before_staging(self):
        results = [Mock(returncode=0, stdout=b'2026-12-28T02:00:00Z'),
                   Mock(returncode=0, stdout=b'2026-12-28T02:00:02Z')]
        with patch.object(saved_script.subprocess, 'run', side_effect=results) as api, redirect_stdout(io.StringIO()):
            self.prepare(saved=sample(), run_id='123')
        self.assertEqual(self.output.read_text(), sample())
        self.assertEqual(api.call_count, 2)
        self.assertIn('/secrets/DAY2_SAVED_SCRIPT', api.call_args_list[0].args[0][2])
        self.assertIn('/runs/123', api.call_args_list[1].args[0][2])
        self.assertTrue(all(call.args[0][1] == 'api' for call in api.call_args_list))

    def test_newer_or_same_second_saved_revision_stops_stale_queued_reuse(self):
        for updated in (b'2026-12-28T02:00:02Z', b'2026-12-28T02:00:03Z'):
            results = [Mock(returncode=0, stdout=updated),
                       Mock(returncode=0, stdout=b'2026-12-28T02:00:02Z')]
            with patch.object(saved_script.subprocess, 'run', side_effect=results), \
                    self.assertRaisesRegex(Bad, 'Start a new run'):
                self.prepare(saved=sample(), run_id='123')
            self.assertFalse(self.output.exists())

    def test_snapshot_permission_transport_or_metadata_errors_do_not_render(self):
        for result in (Mock(returncode=1), Mock(returncode=0, stdout=b'null'),
                       Mock(returncode=0, stdout=b'2026-12-28T02:00:00')):
            with patch.object(saved_script.subprocess, 'run', return_value=result), \
                    self.assertRaisesRegex(Bad, 'Cannot confirm'):
                self.prepare(saved=sample(), run_id='123')
            self.assertFalse(self.output.exists())

    def test_video_entry_point_reads_staged_saved_script_when_paste_is_blank(self):
        self.output.write_text(sample())
        event = self.root / 'event.json'
        event.write_text(json.dumps({'inputs': {'paste': '', 'render_profile': 'final'}}))
        argv = ['script_video', '--master', str(self.root), '--design', str(self.root),
                '--work', str(self.root / 'work'), '--root', str(self.root), '--script-file', str(self.output)]
        with patch.dict(os.environ, {'GITHUB_EVENT_PATH': str(event)}), patch('sys.argv', argv), \
                patch.object(script_video, 'load_data', return_value={'gw': 18}) as data, \
                patch.object(script_video, 'plan', return_value=({}, [])), \
                patch.object(script_video, 'render', return_value=self.root / 'mock.mp4') as render, \
                patch.object(script_video, 'upload') as upload, redirect_stdout(io.StringIO()):
            script_video.main()
        self.assertEqual(data.call_args.args[0], script_video.parse(sample())[0])
        self.assertEqual(render.call_args.args[-1], 'final')
        upload.assert_called_once_with(self.root / 'mock.mp4', 18)


if __name__ == '__main__':
    unittest.main()
