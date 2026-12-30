import io
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import zipfile
from xg_reports.current_edition import core_artifact, fetch, stage_metrics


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


class MetricsSelection(unittest.TestCase):
    def test_prefer_verified_metrics_without_full_decision_package(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            consumer=root/'consumer';consumer.mkdir()
            metrics=root/'exports'/'metrics_current';metrics.mkdir(parents=True)
            (metrics/'receipt.json').write_text('{}')
            (metrics/'current-predictions.json.gz').write_bytes(b'fixture')
            result={"start_gameweek":19}
            def stage(source, output, *args):
                self.assertEqual(source,metrics)
                output.mkdir();(output/'current-predictions.json').write_bytes(b'canonical')
                return result
            with patch('xg_reports.current_edition.official_context',return_value=({},[])), \
                 patch('xg_reports.current_edition.stage_metrics',side_effect=stage), \
                 patch('xg_reports.current_edition.fetch_full') as full:
                self.assertEqual(fetch(consumer,root/'output','read-token'),result)
            full.assert_not_called()
            self.assertEqual((root/'output'/'current-predictions.json').read_bytes(),b'canonical')

    def test_metrics_bytes_and_receipt_preserved_and_downstream_gate_called(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);metrics=root/'metrics';metrics.mkdir()
            receipt={"start_gameweek":19}
            receipt_raw=json.dumps(receipt).encode()
            raw=b'{"fixture":"canonical-original"}'
            (metrics/'receipt.json').write_bytes(receipt_raw)
            (metrics/'current-predictions.json.gz').write_bytes(gzip.compress(raw))
            now=datetime(2026,12,30,16,tzinfo=timezone.utc)
            boot={"events":[{"id":19,"deadline_time":"2027-01-01T18:30:00Z"}]}
            with patch('vortex.day1_master_xpts.verify_master_checkout',return_value='verified-pub') as provenance, \
                 patch('vortex.day1_master_xpts.canonical_view') as validate, \
                 patch('xg_reports.analysis.load_edition',return_value=({},receipt)) as gate:
                self.assertEqual(stage_metrics(metrics,root/'out',boot,[],now),receipt)
                provenance.assert_called_once_with(metrics, receipt)
                validate.assert_called_once_with(raw,receipt,boot,[],19,now=now)
                gate.assert_called_once_with(root/'out',boot,[],now)
            self.assertEqual((root/'out'/'current-predictions.json').read_bytes(),raw)
            self.assertEqual((root/'out'/'receipt.json').read_bytes(),receipt_raw)

    def test_invalid_metrics_and_stale_full_fail_before_output(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);consumer=root/'consumer';consumer.mkdir()
            metrics=root/'exports'/'metrics_current';metrics.mkdir(parents=True)
            (metrics/'receipt.json').write_text('{}');(metrics/'current-predictions.json.gz').write_bytes(b'bad')
            def full(source, output, token):
                output.mkdir();return {"start_gameweek":18}
            with patch('xg_reports.current_edition.official_context',return_value=({},[])), \
                 patch('xg_reports.current_edition.stage_metrics',side_effect=ValueError('bad digest')), \
                 patch('xg_reports.current_edition.fetch_full',side_effect=full), \
                 patch('xg_reports.analysis.load_edition',side_effect=ValueError('Edition is for the wrong official upcoming GW')):
                with self.assertRaisesRegex(ValueError,'wrong official upcoming GW'):
                    fetch(consumer,root/'out','read-token')
            self.assertFalse((root/'out').exists())

    def test_corrupt_metrics_digest_rejected_without_output(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);metrics=root/'metrics';metrics.mkdir()
            (metrics/'receipt.json').write_text(json.dumps({"forecast_sha256":"0"*64,"start_gameweek":19}))
            (metrics/'current-predictions.json.gz').write_bytes(gzip.compress(b'corrupt'))
            boot={"events":[{"id":19,"deadline_time":"2027-01-01T18:30:00Z"}]}
            with patch('vortex.day1_master_xpts.verify_master_checkout',return_value='verified-pub'):
                with self.assertRaisesRegex(ValueError,'checksum mismatch'):
                    stage_metrics(metrics,root/'out',boot,[],datetime(2026,12,30,tzinfo=timezone.utc))
            self.assertFalse((root/'out').exists())

    def test_missing_metrics_uses_independently_current_full_package(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);consumer=root/'consumer';consumer.mkdir()
            result={"start_gameweek":19}
            def full(source, output, token):
                output.mkdir()
                (output/'current-predictions.json').write_bytes(b'full')
                return result
            with patch('xg_reports.current_edition.official_context',return_value=({},[])), \
                 patch('xg_reports.current_edition.fetch_full',side_effect=full), \
                 patch('xg_reports.analysis.load_edition',return_value=({},result)) as gate:
                self.assertEqual(fetch(consumer,root/'out','read-token'),result)
            gate.assert_called_once()
            self.assertEqual((root/'out'/'current-predictions.json').read_bytes(),b'full')
