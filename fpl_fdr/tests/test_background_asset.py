"""Regression for the approved Drive artwork's actual JPEG encoding."""
import base64
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from fpl_fdr.assets import background_uri, load


def image_bytes(fmt, size=(160, 90)):
    buf = io.BytesIO()
    Image.new('RGB', size, '#c6f5fd').save(buf, format=fmt)
    return buf.getvalue()


class BackgroundTests(unittest.TestCase):
    def test_real_format_not_filename_or_declared_mime(self):
        for fmt, mime in [('PNG', 'image/png'), ('JPEG', 'image/jpeg')]:
            with self.subTest(fmt=fmt):
                data = image_bytes(fmt)
                prefix, encoded = background_uri(data).split(',', 1)
                self.assertEqual(prefix, f'data:{mime};base64')
                self.assertEqual(base64.b64decode(encoded), data)

    def test_non_widescreen_rejected(self):
        with self.assertRaises(ValueError):
            background_uri(image_bytes('JPEG', (160, 100)))

    def test_misnamed_jpeg_retains_pin_and_original_bytes(self):
        master = image_bytes('PNG')
        template = image_bytes('JPEG')
        config = {
            'artwork_sha256': hashlib.sha256(master).hexdigest(),
            'artwork_url': 'unused',
            'vortex_crop': [0, 0, 0.5, 0.5],
            'epl_crop': [0.5, 0, 1, 0.5],
            'background_template_name': 'VORTEX_BACKGROUND_TEMPLATE.png',
            'background_template_sha256': hashlib.sha256(template).hexdigest(),
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'approved_master.png').write_bytes(master)
            path = root / config['background_template_name']
            path.write_bytes(template)
            with patch.dict('os.environ', {'FPL_FDR_BACKGROUND_TEMPLATE': ''}):
                result = load(None, root, [], config)
                self.assertTrue(result['background'].startswith('data:image/jpeg;base64,'))
                self.assertEqual(path.read_bytes(), template)
                config['background_template_sha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                    load(None, root, [], config)
