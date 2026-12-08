import ast
import hashlib
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from fpl_fdr import source, vendor
from fpl_fdr.config import load
from wc_fh.forecast_compat import patch_forecast_loader


class BundledModelTest(unittest.TestCase):
    def test_offline_load_uses_exact_revision_without_runtime_cache(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            trap = root / 'vortex_fixture_model.py'
            trap.write_text("raise RuntimeError('mutable cached code executed')")
            network = Mock()
            model = source.module(network, root, load()['source'])
            network.request.assert_not_called()
            self.assertEqual(model.CANONICAL_MODEL_VERSION, 'VORTEX-V1-PHASE4-POISSON-CS-FDR')
            self.assertEqual(hashlib.sha256(vendor.verified_source(vendor.SOURCE_SHA256)).hexdigest(),
                             load()['source']['vortex_sha256'])

    def test_bundled_mutation_or_different_pin_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'revision'):
            vendor.verified_source("0" * 64)
        with TemporaryDirectory() as temp:
            rogue = Path(temp) / 'model.py'
            rogue.write_bytes(b'raise RuntimeError("never execute")')
            with patch.object(vendor, 'SOURCE_PATH', rogue):
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    vendor.verified_source(vendor.SOURCE_SHA256)

    def test_continuous_fdr_math_matches_day1_and_original_pinned_day3(self):
        # Day 1 protects its original multi-cell source; parse just these
        # top-level declarations (the notebook contains Colab-only cells).
        day1 = (Path(__file__).resolve().parents[2] / '1_final_day1.py').read_text()
        model = {f.name: f for f in ast.parse(vendor.verified_source(vendor.SOURCE_SHA256)).body
                 if isinstance(f, ast.FunctionDef)}
        for name in ('_vx_phase4_clip_fdr', 'vx_phase4_attack_fdr', 'vx_phase4_defence_fdr'):
            match = re.search(r'^def ' + name + r'\([^\n]*(?:\n[ \t]+[^\n]*|\n(?=\n))*', day1, re.M)
            self.assertIsNotNone(match)
            self.assertEqual(ast.dump(ast.parse(match.group()).body[0]), ast.dump(model[name]))

    def test_wc_fh_replaces_only_the_code_fetch_preserves_independent_hash_guard(self):
        src = """VX_DAY3_MODEL_URL = 'original'
VX_DAY3_MODEL_SHA256 = 'real'
try:
    _vx_model_response = _vx_model_requests.get(VX_DAY3_MODEL_URL, timeout=35)
    _vx_model_response.raise_for_status()
except _vx_model_requests.RequestException as exc:
    raise RuntimeError('source unavailable') from exc
_VX_MODULE_SOURCE = _vx_model_response.content.decode('utf-8')
if _vx_model_hashlib.sha256(_vx_model_response.content).hexdigest() != VX_DAY3_MODEL_SHA256:
    raise RuntimeError('invalid pinned source')
import vortex_upstream_fdr
"""
        patched = patch_forecast_loader(src)
        compile(patched, 'wc-fh-model-cell', 'exec')
        self.assertNotIn('_vx_model_requests.get(', patched)
        self.assertIn('_wc_fh_verified_source(VX_DAY3_MODEL_SHA256)', patched)
        self.assertIn('_vx_model_hashlib.sha256(_wc_fh_model_bytes)', patched)
        self.assertLess(patched.index('invalid pinned source'), patched.index('import vortex_upstream_fdr'))
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            patch_forecast_loader(src.replace('get(VX_DAY3_MODEL_URL', "get('different'"))


if __name__ == '__main__':
    unittest.main()
