"""Day 2 official image recovery never relaxes the final portrait gate."""
from io import BytesIO
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import requests

from day2.player_images import install_player_images

CODE = 223094
ROOT = "https://resources.premierleague.com"
CURRENT = f"{ROOT}/premierleague25/photos/players/500x500/{CODE}.png"
EXTRA = f"{ROOT}/premierleague25/photos/players/110x140/{CODE}.png"


def response(status, content=b"", mime="image/png"):
    return SimpleNamespace(status_code=status, content=content, headers={"content-type": mime})


class OfficialPortraitRecoveryTests(unittest.TestCase):
    def setUp(self):
        work = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", {"DAY2_QUALITY": "final"}))
        self.enterContext(patch("day2.player_images.sleep"))
        image = Image.effect_noise((110, 140), 75)
        blob = BytesIO()
        image.save(blob, format="PNG")
        self.png = blob.getvalue()
        self.namespace = {
            "bootstrap": {"elements": [{"id": 1, "code": CODE, "team": 2}], "teams": [{"id": 2, "code": 3}]},
            "DATA_DIR": work, "vx_player_visual": lambda _: None,
            "_vxv_fetch_bytes": lambda _: (self.png, "image/png"),
            "_vxv_data_uri": lambda *_: "official crest",
        }
        install_player_images(self.namespace)
        self.visual = self.namespace["vx_player_visual"]
        self.session = self.namespace["_day2_wc_fh_image_module"]._session

    def test_temporary_status_recovers_without_changing_player(self):
        with patch.object(self.session, "get", side_effect=[response(503), response(200, self.png)]) as get:
            self.assertEqual(self.visual({"id": 1})["kind"], "photo")
        self.assertEqual([c.args[0] for c in get.call_args_list], [CURRENT, CURRENT])

    def test_added_official_size_without_guessing_identity(self):
        def fetch(url, **_):
            return response(200, self.png) if url == EXTRA else response(404)
        with patch.object(self.session, "get", side_effect=fetch) as get:
            self.assertEqual(self.visual({"id": 1})["reason"], "official_portrait")
        self.assertEqual(get.call_args.args[0], EXTRA)
        self.assertEqual(get.call_count, 5)

    def test_transport_disconnect_has_one_retry_then_next_official_candidate(self):
        lost = requests.exceptions.ChunkedEncodingError("interrupted")
        with patch.object(self.session, "get", side_effect=[lost, lost, response(200, self.png)]) as get:
            self.assertEqual(self.visual({"id": 1})["kind"], "photo")
        self.assertEqual([c.args[0] for c in get.call_args_list[:2]], [CURRENT, CURRENT])
        self.assertNotEqual(get.call_args.args[0], CURRENT)

    def test_final_rejects_invalid_portraits_and_does_not_accept_shirt(self):
        def fetch(url, **_):
            return response(200, self.png) if "shirts" in url else response(200, b"<html>not a portrait</html>")
        with patch.object(self.session, "get", side_effect=fetch) as get:
            with self.assertRaisesRegex(RuntimeError, "Missing official Day 2 portrait"):
                self.visual({"id": 1})
        self.assertEqual(get.call_count, 6)

    def test_final_still_requires_valid_club_crest(self):
        self.namespace["_vxv_fetch_bytes"] = lambda _: (b"bad crest", "image/png")
        with patch.object(self.session, "get", return_value=response(200, self.png)):
            with self.assertRaisesRegex(RuntimeError, "Missing official Day 2 club crest"):
                self.visual({"id": 1})
