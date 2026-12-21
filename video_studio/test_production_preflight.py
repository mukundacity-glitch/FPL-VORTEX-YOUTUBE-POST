import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from video_studio.production_preflight import checked_asset, approved_font, blockers


class ProductionPreflightTests(unittest.TestCase):
    def test_asset_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'asset.png'
            p.write_bytes(b'original')
            record={'path':str(p),'sha256':hashlib.sha256(b'original').hexdigest()}
            self.assertEqual(checked_asset(record),p)
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                checked_asset(record)

    def test_bundled_font_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/'fonts'/'test.ttf'
            p.parent.mkdir()
            p.write_bytes(b'font')
            digest=hashlib.sha1(b'blob 4\x00font').hexdigest()
            (root/'fonts.json').write_text(json.dumps({'fonts':[{'file':'test.ttf','git_blob':digest}]}))
            self.assertEqual(approved_font(root,'test.ttf'),p)
            p.write_bytes(b'bad')
            with self.assertRaises(ValueError):
                approved_font(root,'test.ttf')

    def test_blocked_data_and_no_false_final_success(self):
        scene={'unbound_sources':['GAME_STATE'],'missing_player_ids':[],
               'ambiguous_players':[],'player_cards':[{'player_id':1}]}
        reasons=blockers({'scenes':[scene]},{'unresolved_sections':['intro']})
        self.assertIn('Required verified scene reports missing',reasons)
        self.assertIn('Actual player kit visual approval pending',reasons)
        self.assertIn('Final episode, visual and audio review evidence not recorded at PNG preflight',reasons)
