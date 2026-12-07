"""Repository template precedence, pinned bytes and pixel preservation."""
import base64
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

from fpl_fdr import assets
from fpl_fdr.config import load as load_config


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()['presentation']
        self.original = Path(assets.__file__).with_name(self.config['background_template_name'])

    def test_original_prefers_repo_and_padding_keeps_every_pixel(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ, {'FPL_FDR_BACKGROUND_TEMPLATE': '/missing.png'}
        ):
            root = Path(directory)
            cached = root / self.original.name
            cached.write_bytes(b'stale')
            client = Mock()
            result = assets.load(client, root, [], self.config)
            client.request.assert_not_called()
            prefix, encoded = result['background'].split(',', 1)
            self.assertEqual(prefix, 'data:image/png;base64')
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as rendered, Image.open(self.original) as original:
                self.assertEqual(rendered.size, (1680, 945))
                self.assertIsNone(ImageChops.difference(rendered.crop((4, 2, 1676, 943)), original).getbbox())
            self.assertEqual(cached.read_bytes(), self.original.read_bytes())
            receipt = json.loads((root / 'asset_receipt.json').read_text())
            self.assertEqual(receipt['background_origin'], 'repository')

    def test_missing_repo_fallback_order_and_pin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'cache'
            override = Path(directory) / 'manual.png'
            override.write_bytes(self.original.read_bytes())
            with patch.object(assets, '__file__', str(Path(directory) / 'assets.py')):
                with patch.dict(os.environ, {'FPL_FDR_BACKGROUND_TEMPLATE': ''}):
                    with self.assertRaisesRegex(RuntimeError, 'template missing'):
                        assets.load(None, root, [], self.config)
                with patch.dict(os.environ, {'FPL_FDR_BACKGROUND_TEMPLATE': str(override)}):
                    assets.load(None, root, [], self.config)
                    self.assertEqual(json.loads((root / 'asset_receipt.json').read_text())['background_origin'], 'manual')
                    override.write_bytes(b'wrong')
                    with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                        assets.load(None, root, [], self.config)
                with patch.dict(os.environ, {'FPL_FDR_BACKGROUND_TEMPLATE': ''}):
                    assets.load(None, root, [], self.config)
                    self.assertEqual(json.loads((root / 'asset_receipt.json').read_text())['background_origin'], 'cache')

    def test_source_zip_includes_png_without_reading_it_as_utf8(self):
        import zipfile
        from fpl_fdr.pipeline import write_source_package

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            write_source_package(output, self.original.parent)
            with zipfile.ZipFile(output / 'FPL-FDR_SOURCE.zip') as bundle:
                self.assertEqual(bundle.read('fpl_fdr/' + self.original.name), self.original.read_bytes())
            text = (output / 'FPL-FDR_FULL_CODE.md').read_text(encoding='utf-8')
            self.assertIn(self.config['background_template_sha256'], text)
