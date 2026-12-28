"""Pasted-script forecasts follow the already-approved automatic export preference."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from day2 import master, test_canonical_master
from day2.script_video import Bad, script_forecast


class ScriptForecastTests(unittest.TestCase):
    def setUp(self):
        fixture = test_canonical_master.CanonicalMasterTests()
        fixture.setUp()
        self.raw, self.receipt = fixture.raw, fixture.receipt
        self.boot, self.fixtures, self.now = fixture.boot, fixture.fixtures, fixture.now
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.selected = Path(self.tmp.name) / 'exports/topic3_current'
        self.metrics = self.selected.with_name('metrics_current')
        self.real_view = master.canonical_view

    def write(self, path, raw=None, receipt=None):
        path.mkdir(parents=True, exist_ok=True)
        with gzip.open(path / 'current-predictions.json.gz', 'wb') as output:
            output.write(self.raw if raw is None else raw)
        (path / 'receipt.json').write_text(json.dumps(self.receipt if receipt is None else receipt))

    def read(self):
        # Use the real canonical checks at the fixture's fixed observation time.
        def canonical(*args, **kwargs):
            return self.real_view(*args, now=self.now, **kwargs)
        with patch('day2.master.canonical_view', side_effect=canonical) as validate:
            result = script_forecast(self.selected, self.boot, self.fixtures, 37,
                                     [p['id'] for p in self.boot['elements']])
        self.assertEqual(validate.call_args.kwargs['picked'], [p['id'] for p in self.boot['elements']])
        return result

    def test_new_metrics_are_used_while_selected_archive_is_old(self):
        self.write(self.selected, raw=b'old archive must not be used')
        self.write(self.metrics)
        with patch('vortex.day1_master_xpts.verify_master_checkout') as provenance:
            view, receipt = self.read()
        provenance.assert_called_once_with(self.metrics, self.receipt)
        self.assertEqual(view['forecast_sha256'], receipt['forecast_sha256'])
        self.assertFalse(view['forecast_recomputed'])
        self.assertEqual(receipt, self.receipt)

    def test_selected_archive_still_works_when_metrics_are_absent(self):
        self.write(self.selected)
        with patch('vortex.day1_master_xpts.verify_master_checkout') as provenance:
            view, receipt = self.read()
        provenance.assert_called_once_with(self.selected, self.receipt)
        self.assertEqual(view['forecast_sha256'], receipt['forecast_sha256'])

    def test_bad_metrics_checksum_does_not_fall_back_to_archive(self):
        self.write(self.selected)
        self.write(self.metrics, raw=self.raw + b' ')
        with patch('vortex.day1_master_xpts.verify_master_checkout') as provenance, \
                self.assertRaisesRegex(Bad, 'checksum'):
            self.read()
        provenance.assert_called_once_with(self.metrics, self.receipt)

    def test_bad_metrics_provenance_is_rejected_before_binding(self):
        self.write(self.selected)
        self.write(self.metrics)
        with patch('vortex.day1_master_xpts.verify_master_checkout', side_effect=ValueError('untrusted publication')), \
                patch('day2.master.canonical_view') as validate, self.assertRaisesRegex(Bad, 'untrusted publication'):
            script_forecast(self.selected, self.boot, self.fixtures, 37, [])
        validate.assert_not_called()

    def test_stale_metrics_are_not_bypassed_with_the_selected_archive(self):
        self.write(self.selected)
        self.write(self.metrics)
        with patch('vortex.day1_master_xpts.verify_master_checkout'), \
                patch('day2.master.canonical_view', side_effect=ValueError('before the latest finished match')) as validate, \
                self.assertRaisesRegex(Bad, 'latest finished match'):
            script_forecast(self.selected, self.boot, self.fixtures, 37, [])
        self.assertEqual(validate.call_count, 1)

    def test_script_checkout_includes_both_canonical_exports(self):
        workflow = (Path(__file__).parents[1] / '.github/workflows/day-2.yml').read_text()
        script = workflow.split('  script-video:', 1)[1]
        self.assertIn('exports/topic3_current', script)
        self.assertIn('exports/metrics_current', script)


if __name__ == '__main__':
    unittest.main()
