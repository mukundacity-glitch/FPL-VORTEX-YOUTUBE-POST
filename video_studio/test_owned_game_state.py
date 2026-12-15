import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from video_studio.owned_game_state import load_game_state


class OwnedGameStateTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,15,10,tzinfo=timezone.utc)
        self.stamp='2026-12-15T09:00:00+00:00'
        self.boot={'teams':[{'id':1,'name':'Home'},{'id':2,'name':'Away'}]}
        self.fixture={'id':1,'event':15,'finished':False,'finished_provisional':True,
                      'team_h':1,'team_a':2,'team_h_score':1,'team_a_score':0,
                      'kickoff_time':'2026-12-14T20:00:00+00:00'}
        self.data={'schema_version':1,'generated_at':self.stamp,'source_snapshot_at':self.stamp,
                   'through_gameweek':15,'next_gameweek':16,'source_commit':'a'*40,
                   'period':{'provisional':True},
                   'timelines':[dict(fixture_id=1,home=1,away=2,kickoff=self.fixture['kickoff_time'],
                        score=[1,0],goals=[{'side':'h','minute':45}],provenance={'provider':'test'})],
                   'game_state':[dict(team_id=1,matches=1,winning=50.,drawing=50.,losing=0.),
                                 dict(team_id=2,matches=1,winning=0.,drawing=50.,losing=50.)]}

    def stage(self,root):
        raw=gzip.compress(json.dumps(self.data).encode())
        (root/'latest.json.gz').write_bytes(raw)
        receipt={k:self.data[k] for k in ('generated_at','through_gameweek','next_gameweek','source_commit')}
        receipt.update(schema_version=1,complete=True,sha256=hashlib.sha256(raw).hexdigest(),
                       verified_fixtures=1,expected_fixtures=1,provider_counts={'test':1})
        (root/'status.json').write_text(json.dumps(receipt))

    def test_verified_provisional_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.stage(root)
            result=load_game_state(root,self.boot,[self.fixture],16,now=self.now)
            self.assertEqual(result['verified_fixture_count'],1)
            self.assertEqual(result['rows'][0]['winning'],50.)
            self.assertTrue(result['observed_period']['provisional'])

    def test_archive_cannot_omit_completed_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.stage(root)
            with self.assertRaisesRegex(ValueError,'exact current completed fixtures'):
                load_game_state(root,self.boot,[self.fixture,dict(self.fixture,id=2)],16,now=self.now)

    def test_tampered_summary_is_rejected(self):
        self.data['game_state'][0]['winning']=60.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.stage(root)
            with self.assertRaisesRegex(ValueError,'differs from verified timelines'):
                load_game_state(root,self.boot,[self.fixture],16,now=self.now)
