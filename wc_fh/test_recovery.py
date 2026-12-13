from base64 import b64decode
from io import BytesIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from PIL import Image
from wc_fh.notebook_assets import archived_artwork, patch_artwork
from wc_fh.v3.model.ingestion.historical_source import source_revision


class Recovery(unittest.TestCase):
    def test_no_change_to_real_art(self):
        self.assertEqual(patch_artwork("original"), "original")
        for data in archived_artwork().values():
            with Image.open(BytesIO(b64decode(data, validate=True))) as image:
                image.verify()

    def test_github_quota_keeps_immutable_revision(self):
        def limited(url):
            raise HTTPError(url, 403, "rate limit", None, None)
        with patch("subprocess.run") as git:
            git.return_value.stdout = "a"*40 + "\trefs/heads/main\n"
            self.assertEqual(source_revision(limited), "a"*40)
            git.return_value.stdout = "main\trefs/heads/main\n"
            with self.assertRaises(ValueError):
                source_revision(limited)
