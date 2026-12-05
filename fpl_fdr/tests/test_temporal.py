"""Adversarial availability, revision, membership and replay-isolation tests."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from fpl_fdr import temporal as t
from fpl_fdr.config import load
from fpl_fdr.feeds import Client
from fpl_fdr.source import replay
from fpl_fdr.strength import fit
from fpl_fdr.reproducibility import compare, freeze, snapshot_manifest


def observed(**values):
    return {'id':'match-1','source_as_of_utc':'2026-01-01T09:00:00Z',
            'fetched_at_utc':'2026-01-01T10:00:00Z','available_at_utc':'2026-01-01T10:00:00Z',**values}


class TemporalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_future_revision_does_not_rewrite_historical_features(self):
        old=observed(xg=1.)
        future=observed(xg=99.,fetched_at_utc='2026-01-03T10:00:00Z',available_at_utc='2026-01-03T10:00:00Z')
        rows=t.asof_rows([old,future],'2026-01-02T00:00:00Z',('id',),('xg',))
        self.assertEqual(rows[0]['xg'],1.)
        self.assertEqual(t.asof_rows([future],'2026-01-02T00:00:00Z',('id',),('xg',)),[])

    def test_availability_is_controlling_not_event_or_source_date(self):
        row=observed(event_date='2025-12-01',xg=2.,source_as_of_utc='2025-12-02T00:00:00Z',
                     fetched_at_utc='2026-01-03T00:00:00Z',available_at_utc='2026-01-03T00:00:00Z')
        self.assertEqual(t.asof_rows([row],'2026-01-02T00:00:00Z',('id',),('xg',)),[])
        self.assertEqual(len(t.asof_rows([row],'2026-01-03T00:00:00Z',('id',),('xg',))),1)

    def test_future_fixture_event_can_be_known_before_deadline(self):
        row=observed(kickoff='2026-08-01T15:00:00Z')
        self.assertEqual(t.asof_rows([row],'2026-01-02T00:00:00Z',('id',),('kickoff',))[0]['kickoff'],row['kickoff'])

    def test_missing_naive_and_reversed_timestamps_fail_closed(self):
        for row in [{'id':1},observed(fetched_at_utc='2026-01-01T10:00:00'),
                    observed(source_as_of_utc='2026-01-01T11:00:00Z'),
                    observed(available_at_utc='2026-01-01T09:00:00Z')]:
            with self.subTest(row=row),self.assertRaises(ValueError):t.validate_timing(row)

    def test_postmatch_xp_features_are_never_selectable(self):
        for field in ('xP','xp','ep_this','EP_THIS'):
            with self.assertRaises(ValueError):t.asof_rows([observed(**{field:20})],'2026-01-02T00:00:00Z',('id',),(field,))

    def test_same_time_conflicting_revisions_are_rejected(self):
        with self.assertRaises(ValueError):t.asof_rows([observed(xg=1),observed(xg=2)],'2026-01-02T00:00:00Z',('id',),('xg',))

    def test_historical_membership_cannot_use_present_day_team(self):
        old=observed(player_uid='p1',valid_from='2025-08-01T00:00:00Z',valid_to=None,team_uid='A')
        future=observed(player_uid='p1',valid_from='2026-02-01T00:00:00Z',valid_to=None,team_uid='B',
                        fetched_at_utc='2026-02-01T00:00:00Z',available_at_utc='2026-02-01T00:00:00Z')
        self.assertEqual(t.membership_at([old,future],'p1','2026-01-02T00:00:00Z','2026-01-02T00:00:00Z')['team_uid'],'A')
        self.assertIsNone(t.membership_at([future],'p1','2026-01-02T00:00:00Z','2026-01-02T00:00:00Z'))

    def test_corrected_closed_membership_does_not_revert_to_old_open_row(self):
        old=observed(player_uid='p1',valid_from='2025-08-01T00:00:00Z',valid_to=None,team_uid='A')
        corrected={**old,'valid_to':'2026-01-05T00:00:00Z','fetched_at_utc':'2026-01-03T00:00:00Z','available_at_utc':'2026-01-03T00:00:00Z'}
        self.assertIsNone(t.membership_at([old,corrected],'p1','2026-01-04T00:00:00Z','2026-01-06T00:00:00Z'))
        overlap=observed(player_uid='p1',valid_from='2025-09-01T00:00:00Z',valid_to=None,team_uid='B')
        with self.assertRaises(ValueError):t.membership_at([old,overlap],'p1','2026-01-02T00:00:00Z','2026-01-02T00:00:00Z')

    def test_training_future_revision_excluded_and_missing_times_not_certified(self):
        legacy={'id':'match-1','kickoff':'2025-12-01T15:00:00+00:00','home':1,'away':2,'season':'2025-2026',
                'home_goals':1,'away_goals':0,'home_xg':1.,'away_xg':.8,'red_card':False}
        old=observed(**legacy)
        future={**old,'home_xg':99.,'fetched_at_utc':'2026-01-03T00:00:00Z','available_at_utc':'2026-01-03T00:00:00Z'}
        now=t.instant('2026-01-02T00:00:00Z');c=load()['strength']
        a=fit([old],now,[1,2],c,'2025-2026');b=fit([old,future],now,[1,2],c,'2025-2026')
        np.testing.assert_array_equal(a.theta,b.theta)
        self.assertEqual(t.training_rows([legacy],now),[legacy])
        with self.assertRaises(ValueError):t.training_rows([legacy],now,strict=True)
        with self.assertRaises(ValueError):t.training_rows([old,legacy],now)

    def test_source_snapshot_revisions_keep_original_schedule_and_hashes(self):
        store=t.Snapshots(self.root/'history')
        old=[{'id':1,'kickoff_time':'2026-01-05T15:00:00Z'}]
        new=[{'id':1,'kickoff_time':'2026-01-10T15:00:00Z'}]
        a=store.record('fixtures',old,'https://user:password@example.test/fixtures?key=secret#x','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')
        b=store.record('fixtures',new,'https://example.test/fixtures','2026-01-03T00:00:00Z','2026-01-03T00:00:00Z')
        self.assertEqual(a['source'],'https://example.test/fixtures')
        self.assertEqual(store.latest('fixtures','2026-01-02T00:00:00Z'),old)
        self.assertEqual(store.latest('fixtures','2026-01-04T00:00:00Z'),new)
        self.assertEqual(store.read(a),old)
        self.assertNotEqual(a['payload_sha256'],b['payload_sha256'])
        self.assertIsNone(a['source_as_of_utc'])

    def test_corrupted_snapshot_or_receipt_blocks_reuse(self):
        store=t.Snapshots(self.root)
        r=store.record('f',[1],'https://example.test/','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')
        obj=self.root/'objects'/(r['payload_sha256']+'.json');obj.write_text('[2]')
        with self.assertRaises(ValueError):store.read(r)
        with self.assertRaises(ValueError):store.record('f',[1],'https://example.test/','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')
        receipt=next((self.root/'observations').glob('*.json'));receipt.write_text('{}')
        with self.assertRaises(ValueError):store.latest('f','2026-01-02T00:00:00Z')

    def test_stale_cache_does_not_refresh_observation_time(self):
        c=load()['source'];c['ttl_seconds']['fixtures']=0
        client=Client(self.root,c)
        client.request=lambda *a,**k:[{'id':1}]
        first=client.feed('f','https://example.test/','fixtures',lambda data:None)
        client.now+=timedelta(seconds=2)
        client.request=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('offline'))
        second=client.feed('f','https://example.test/','fixtures',lambda data:None)
        self.assertTrue(second.stale);self.assertEqual(first.receipt()['available_at_utc'],second.receipt()['available_at_utc'])
        self.assertEqual(len(list((self.root/'history/observations').glob('*.json'))),1)
        with self.assertRaises(ValueError):t.archive_feeds(client,t.instant(first.available_at_utc)-timedelta(seconds=1))

    def test_legacy_cache_first_seen_is_not_backdated(self):
        client=Client(self.root,load()['source'])
        prior=(client.now-timedelta(minutes=1)).isoformat()
        path=self.root/(hashlib.sha256(b'f').hexdigest()+'.json')
        path.write_text(json.dumps({'as_of_utc':prior,'data':[{'id':1}]}))
        client.request=lambda *a,**k:(_ for _ in ()).throw(AssertionError('network unexpected'))
        feed=client.feed('f','https://example.test/','fixtures',lambda data:None)
        self.assertEqual(feed.as_of_utc,prior)
        self.assertGreater(t.instant(feed.available_at_utc),t.instant(prior))
        self.assertEqual(feed.availability_evidence,'legacy_cache_first_observed_now')
        self.assertIsNone(client.snapshots.latest('f',prior))

    def test_replay_cannot_read_current_squad_or_poisoned_override_files(self):
        raw=pd.DataFrame([{'match_date':'2025-12-01T00:00:00Z'}])
        root=self.root/'replay';root.mkdir()
        (root/'team_context_raw.csv').write_text('POISON')
        (root/'team_news_overrides.csv').write_text('POISON')
        original=lambda:None
        model=SimpleNamespace(PHASE1_FPL_CORE_ROOT=self.root,_vx_try_build_fpl_core_team_match_raw=original)
        def rebuild(boot,fixtures,core,input_root,now):
            self.assertEqual(boot['elements'],[{'status':'a'}])
            self.assertEqual(list(input_root.iterdir()),[])
            self.assertEqual(len(model._vx_try_build_fpl_core_team_match_raw()[0]),1)
            return [{'fixture_id':1}]
        model.rebuild=rebuild
        boot={'elements':[{'status':'i','team':99,'minutes':999,'news':'future transfer','expected_goals':99}]}
        self.assertEqual(replay(model,raw,boot,[],t.instant('2026-01-02T00:00:00Z'),root),[{'fixture_id':1}])
        self.assertIs(model._vx_try_build_fpl_core_team_match_raw,original)
        model.rebuild=lambda *a:(_ for _ in ()).throw(RuntimeError('rebuild failed'))
        with self.assertRaises(RuntimeError):replay(model,raw,boot,[],t.instant('2026-01-02T00:00:00Z'),root)
        self.assertIs(model._vx_try_build_fpl_core_team_match_raw,original)
        self.assertEqual((root/'team_context_raw.csv').read_text(),'POISON')

    def test_golden_reference_rejects_changed_predictions_hashes_and_coverage(self):
        reference=json.loads((Path(__file__).parent/'fixtures/incumbent_reference.json').read_text())
        rows=reference['predictions']
        self.assertEqual(compare(reference,copy.deepcopy(rows))['fixtures'],130)
        altered=copy.deepcopy(rows);altered[0]['baseline_home_xg']+=.001
        with self.assertRaises(ValueError):compare(reference,altered)
        with self.assertRaises(ValueError):compare(reference,rows[:-1])
        corrupt=copy.deepcopy(reference);corrupt['predictions'][0]['baseline_home_xg']+=.01
        with self.assertRaises(ValueError):compare(corrupt,rows)
        with self.assertRaises(FileExistsError):freeze(self.root,Path(__file__),Path(__file__))

    def test_field_registry_blocks_unregistered_features(self):
        row=observed(home_xg=1.2)
        self.assertEqual(t.select_features([row],'match_expected_goals','2026-01-02T00:00:00Z',('id',),('home_xg',))[0]['home_xg'],1.2)
        with self.assertRaises(ValueError):t.select_features([row],'match_expected_goals','2026-01-02T00:00:00Z',('id',),('team',))

    def test_legacy_revision_is_observed_before_new_fetch(self):
        c=load()['source'];c['ttl_seconds']['fixtures']=0
        client=Client(self.root,c)
        path=self.root/(hashlib.sha256(b'f').hexdigest()+'.json')
        path.write_text(json.dumps({'as_of_utc':(client.now-timedelta(hours=1)).isoformat(),'data':[{'id':1}]}))
        def fetch(*args,**kw):
            self.assertEqual(client.snapshots.latest('f',datetime.now(timezone.utc)),[{'id':1}])
            return [{'id':2}]
        client.request=fetch
        client.feed('f','https://example.test/','fixtures',lambda data:None)
        self.assertEqual(client.snapshots.latest('f',datetime.now(timezone.utc)),[{'id':2}])

    def test_strict_replay_requires_original_observations(self):
        raw=pd.DataFrame([{'match_date':'2025-12-01T00:00:00Z'}])
        model=SimpleNamespace()
        with self.assertRaises(ValueError):replay(model,raw,{'elements':[]},[],t.instant('2026-01-02T00:00:00Z'),self.root,strict=True)
        store=t.Snapshots(self.root/'observed')
        with self.assertRaises(ValueError):replay(model,raw,{'elements':[]},[],t.instant('2026-01-02T00:00:00Z'),self.root,strict=True,observed_inputs=store)

    def test_incumbent_replay_excludes_in_progress_outcomes_and_redacts_scores(self):
        raw=pd.DataFrame([{'match_date':'2026-01-02T10:00:00Z'}])
        original=lambda:None
        model=SimpleNamespace(PHASE1_FPL_CORE_ROOT=self.root,_vx_try_build_fpl_core_team_match_raw=original)
        future={'id':1,'finished':True,'kickoff_time':'2026-01-02T10:00:00Z','team_h_score':9,'team_a_score':0,'stats':[{'future':99}],'minutes':90,'started':True}
        def rebuild(boot,fixtures,core,input_root,now):
            self.assertTrue(model._vx_try_build_fpl_core_team_match_raw()[0].empty)
            self.assertFalse(fixtures[0]['finished']);self.assertIsNone(fixtures[0]['team_h_score'])
            self.assertEqual(fixtures[0]['stats'],[]);self.assertEqual(fixtures[0]['minutes'],0)
            return []
        model.rebuild=rebuild
        replay(model,raw,{'elements':[{'status':'a'}]},[future],t.instant('2026-01-02T11:00:00Z'),self.root)
        self.assertEqual(future['team_h_score'],9)

    def test_timestamped_incumbent_match_revisions_select_only_available_xg(self):
        identity={'season':'2025-26','match_date':'2025-12-01T15:00:00Z','team_id':1,'opponent_id':2,'venue':'H'}
        old=observed(**identity,npxg_for=1.0)
        future=observed(**identity,npxg_for=99.,fetched_at_utc='2026-01-03T00:00:00Z',available_at_utc='2026-01-03T00:00:00Z')
        result=t.safe_match_frame(pd.DataFrame([old,future]),t.instant('2026-01-02T00:00:00Z'),strict=True)
        self.assertEqual(result.npxg_for.tolist(),[1.0])

    def test_valid_schema_cache_corruption_cannot_keep_old_availability(self):
        client=Client(self.root,load()['source']);client.request=lambda *a,**k:[{'id':1}]
        first=client.feed('f','https://example.test/','fixtures',lambda data:None)
        path=self.root/(hashlib.sha256(b'f').hexdigest()+'.json')
        cached=json.loads(path.read_text());cached['data']=[{'id':99}]
        with self.assertRaises(ValueError):client._from_cache(cached,False,'https://example.test/')
        cached=json.loads(path.read_text());cached['available_at_utc']='2025-01-01T00:00:00Z'
        with self.assertRaises(ValueError):client._observe('f',client._from_cache(cached,False,'https://example.test/'),path)
        self.assertEqual(client.snapshots.read(client.snapshots.receipt(first.observation_id)),[{'id':1}])

    def test_unzoned_official_deadline_or_kickoff_is_rejected_before_caching(self):
        from fpl_fdr.feeds import bootstrap,fixtures
        payload={'teams':[{'id':1}],'elements':[{'id':1}],'events':[{'id':1,'deadline_time':'2026-01-02T11:00:00'}]}
        with self.assertRaises(ValueError):bootstrap(payload)
        with self.assertRaises(ValueError):fixtures([{'id':1,'team_h':1,'team_a':2,'kickoff_time':'2026-01-02T15:00:00'}])
