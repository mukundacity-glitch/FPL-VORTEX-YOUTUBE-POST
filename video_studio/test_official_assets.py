import io
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from video_studio.official_assets import identity, urls, stage_assets, stage_image


class OfficialAssetTests(unittest.TestCase):
    def setUp(self):
        self.boot={'elements':[{'id':7,'code':123,'team':1}],
                   'teams':[{'id':1,'code':14,'short_name':'LIV'},{'id':2,'code':3,'short_name':'ARS'}]}
        self.row=dict(player_id=7,player_code=123,team_id=1,club_code=14,
                      weeks=[{'fixtures':[{'opponent_club_code':3}]}])
        im=Image.effect_noise((160,160),70).convert('RGB')
        out=io.BytesIO();im.save(out,format='PNG');self.data=out.getvalue()

    def test_transfer_uses_current_club_code(self):
        p,t=identity(self.row,{7:self.boot['elements'][0]},{1:self.boot['teams'][0]})
        self.assertIn('/500x500/123.png',urls(p,t)['portrait'][0])
        self.assertIn('shirt_14-',urls(p,t)['current_shirt'][0])
        self.assertIn('/t14.png',urls(p,t)['crest'][0])
        self.assertTrue(all('premierleague25/' in u for u in urls(p,t)['portrait']))
        with self.assertRaises(ValueError):
            identity(dict(self.row,club_code=4),{7:p},{1:t})

    def test_staged_asset_identity_and_opponent(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=stage_assets([self.row],self.boot,Path(tmp)/'assets',get=lambda _:self.data)
            record=result['players'][7]
            self.assertEqual(record['club'],'LIV')
            self.assertEqual(record['kit_visual_status'],'requires_visual_review')
            self.assertIn(3,result['crests'])
            self.assertFalse(result['generated_assets'])
            self.assertTrue(Path(record['portrait']['path']).is_file())

    def test_missing_or_invalid_never_substitutes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'photo.png'
            with self.assertRaises(ValueError):
                stage_image(['official'],path,get=lambda _:b'not image'*100)
            self.assertFalse(path.exists())

    def test_report_only_assets_without_hero_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=stage_assets([],self.boot,Path(tmp)/'assets',report_players=[7],report_teams=[2],get=lambda _:self.data)
            self.assertIn(7,result['players'])
            self.assertIn(3,result['crests'])
            self.assertIn(14,result['crests'])
