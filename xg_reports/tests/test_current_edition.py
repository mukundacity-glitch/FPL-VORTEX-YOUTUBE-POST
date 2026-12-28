import io
import unittest
import zipfile
from xg_reports.current_edition import core_artifact


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as out:
        for name, value in files:
            out.writestr(name, value)
    return stream.getvalue()


class ConsumerSidecars(unittest.TestCase):
    def test_only_exact_sidecars_removed_and_inputs_preserved(self):
        raw = archive([('current-predictions.json', b'forecast'), ('receipt.json', b'receipt'),
                       ('metrics/xpts.json', b'metrics'), ('scenarios.json', b'optional'),
                       ('validated_snapshot.json', b'optional odds'), ('../unexpected.json', b'bad')])
        result = core_artifact(raw, max_file=1000, max_total=10000)
        with zipfile.ZipFile(io.BytesIO(result)) as out:
            self.assertEqual(out.read('current-predictions.json'), b'forecast')
            self.assertEqual(out.read('metrics/xpts.json'), b'metrics')
            self.assertEqual(set(out.namelist()), {'current-predictions.json', 'receipt.json', 'metrics/xpts.json', '../unexpected.json'})
            # Unknown/unsafe paths remain visible to the unchanged canonical extractor.

    def test_limits_include_ignored_sidecars(self):
        raw = archive([('scenarios.json', b'large'*100)])
        with self.assertRaisesRegex(ValueError, 'Oversized'):
            core_artifact(raw, max_file=100, max_total=1000)
        with self.assertRaisesRegex(ValueError, 'oversized'):
            core_artifact(raw, max_file=1000, max_total=100)
        symbolic = zipfile.ZipInfo('scenarios.json')
        symbolic.external_attr = (0o120777 << 16)
        with self.assertRaisesRegex(ValueError, 'symbolic-link'):
            core_artifact(archive([(symbolic, 'link')]), max_file=100, max_total=1000)

    def test_no_sidecars_is_byte_identical(self):
        raw = archive([('current-predictions.json', b'forecast')])
        self.assertIs(core_artifact(raw, max_file=1000, max_total=10000), raw)
