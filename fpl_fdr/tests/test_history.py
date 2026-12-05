"""Original evidence recovery, integrity, provenance and horizon regression tests."""
import copy
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

from fpl_fdr.config import load
from fpl_fdr.drive import Drive
from fpl_fdr.forward import archive_file,evaluate,fingerprint,paired_records
from fpl_fdr.history import History,encoded,pair_reason,reconcile,reproduce,unpack,unverified_state_entries,write_immutable
from fpl_fdr.probabilities import summary,score_matrix


class HistoricalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.config=load()
        self.now=datetime(2026,12,4,20,tzinfo=timezone.utc)
        self.deadline=self.now+timedelta(hours=15)
        self.boot={'events':[{'id':14,'deadline_time':self.deadline.isoformat()}]}
        self.fixture={'id':134,'event':14,'team_h':6,'team_a':14,'finished':False,
                      'kickoff_time':(self.deadline+timedelta(hours=2)).isoformat()}
        pred=summary(score_matrix(1.5,1.0,0,self.config['probability']))
        ledger={'134':{'prediction':pred}}
        pairs=paired_records([self.fixture],self.boot,ledger,ledger,self.now,self.config)
        self.payload={'schema':'paired-live-v1','season':'2026-27','as_of_utc':self.now.isoformat(),
                      'fingerprint':fingerprint(self.config),'eligible_for_scoring':True,'pairs':pairs,
                      'raw_match_csv':'original input\n','raw_match_sha256':hashlib.sha256(b'original input\n').hexdigest(),
                      'training_matches':[{'id':'original-label','season':'2025-2026','kickoff':'2025-08-01T19:00:00Z',
                                           'home':6,'away':14,'home_goals':1,'away_goals':0}],
                      'official_bootstrap':self.boot,'official_fixtures':[self.fixture]}

    def archive(self,payload=None):
        path,digest=archive_file(self.root,'2026-27',self.now,payload or self.payload)
        stamp=(self.now+timedelta(seconds=3)).isoformat()
        metadata={'id':digest,'name':path.name,'createdTime':stamp,'modifiedTime':stamp,
                  'md5Checksum':hashlib.md5(path.read_bytes()).hexdigest(),'size':str(path.stat().st_size),
                  'appProperties':dict(Drive.marker)}
        return path,metadata

    def database(self,name='history.sqlite3'):
        h=History(self.root/name)
        self.addCleanup(h.close)
        return h

    def test_idempotent_restore_and_content_deduplicated_labels(self):
        p,m=self.archive(); h=self.database()
        self.assertTrue(h.ingest(p.read_bytes(),m,'2026-27'))
        self.assertFalse(h.ingest(p.read_bytes(),m,'2026-27'))
        revised=copy.deepcopy(self.payload);revised['extra']='new original run'
        p2,m2=self.archive(revised)
        self.assertTrue(h.ingest(p2.read_bytes(),m2,'2026-27'))
        report=h.report('2026-27')
        self.assertEqual(report['archives'],2)
        self.assertEqual(report['distinct_match_label_versions'],1)
        self.assertEqual(report['verified_index_entries'],1)
        recovered=self.database('recovered.sqlite3')
        for path,meta in ((p2,m2),(p,m)):
            recovered.ingest(path.read_bytes(),meta,'2026-27')
        self.assertEqual(report,recovered.report('2026-27'))

    def test_receipt_mutation_and_input_checksum_fail_without_overwrite(self):
        p,m=self.archive();h=self.database();h.ingest(p.read_bytes(),m,'2026-27')
        changed=dict(m,modifiedTime=self.deadline.isoformat())
        with self.assertRaises(ValueError):h.ingest(p.read_bytes(),changed,'2026-27')
        with self.assertRaises(ValueError):h.ingest(p.read_bytes()+b'corruption',m,'2026-27')
        bad=copy.deepcopy(self.payload);bad['raw_match_csv']='changed input'
        path,meta=self.archive(bad)
        with self.assertRaises(ValueError):h.ingest(path.read_bytes(),meta,'2026-27')
        self.assertEqual(h.report('2026-27')['archives'],1)

    def test_hash_filename_and_bounded_decompression(self):
        p,m=self.archive()
        with self.assertRaises(ValueError):unpack(p.read_bytes(),m['name'],'2025-26')
        changed=gzip.compress(encoded(dict(self.payload,selected='changed')))
        with self.assertRaises(ValueError):unpack(changed,m['name'],'2026-27')
        with patch('fpl_fdr.history.MAX_ARCHIVE_BYTES',100):
            with self.assertRaises(ValueError):unpack(p.read_bytes(),m['name'],'2026-27')

    def test_storage_times_and_stale_evidence_never_certified(self):
        _,m=self.archive();p=self.payload['pairs'][0]
        self.assertIsNone(pair_reason(p,self.payload,m))
        for meta,reason in ((dict(m,createdTime=None),'unverified_storage_time'),
                            (dict(m,modifiedTime=self.deadline.isoformat()),'storage_file_modified'),
                            (dict(m,createdTime=self.deadline.isoformat(),modifiedTime=self.deadline.isoformat()),'not_persisted_before_deadline')):
            self.assertEqual(pair_reason(p,self.payload,meta),reason)
        self.assertEqual(pair_reason(p,dict(self.payload,eligible_for_scoring=False),m),'stale_source_snapshot')

    def test_each_horizon_boundary_is_verified_and_mislabels_excluded(self):
        _,m=self.archive()
        for days,label in ((2,'0-2d'),(7,'2-7d'),(28,'7-28d'),(56,'28-56d')):
            asof=self.deadline-timedelta(days=days)
            pair=copy.deepcopy(self.payload['pairs'][0]);pair.update(as_of_utc=asof.isoformat(),horizon=label)
            payload=dict(self.payload,as_of_utc=asof.isoformat())
            stamp=(asof+timedelta(seconds=3)).isoformat()
            meta=dict(m,createdTime=stamp,modifiedTime=stamp)
            self.assertIsNone(pair_reason(pair,payload,meta))
            pair['horizon']='invalid'
            self.assertEqual(pair_reason(pair,payload,meta),'invalid_original_horizon')

    def test_corrupt_database_preserved_not_silently_recreated(self):
        path=self.root/'corrupt.sqlite3';path.write_bytes(b'not a sqlite database')
        import sqlite3
        with self.assertRaises(sqlite3.DatabaseError):History(path)
        self.assertEqual(path.read_bytes(),b'not a sqlite database')

    def test_immutable_local_archives_do_not_overwrite_corruption(self):
        p,_=self.archive();p.write_bytes(b'corruption')
        with self.assertRaises(ValueError):self.archive()
        self.assertEqual(p.read_bytes(),b'corruption')

    def test_scoring_reports_pending_rescheduled_invalid_and_duplicate(self):
        p=copy.deepcopy(self.payload['pairs'][0])
        pending=evaluate({'p':p},[self.fixture],self.boot,self.config)
        self.assertEqual(pending['observation_reasons']['awaiting_result_or_current_fixture_unavailable'],1)
        finished=dict(self.fixture,finished=True,team_h_score=1,team_a_score=0)
        invalid=copy.deepcopy(p);invalid['horizon']='2-7d'
        malformed=copy.deepcopy(p);del malformed['new']['home_cs']
        rows=evaluate({'p':p,'duplicate':p,'invalid':invalid,'malformed':malformed},[finished],self.boot,self.config)
        self.assertEqual(rows['horizons']['0-2d']['fixtures'],1)
        self.assertEqual(rows['excluded_rescheduled_or_invalid'],3)
        self.assertFalse(rows['promotion_passed'])

    def test_missing_cache_recovery_and_second_run_needs_no_download(self):
        p,m=self.archive()
        class Fake:
            root='root'
            def find(self,parent,name):return {'id':name}
            def evidence_files(self,parent):return [m]
            def evidence_bytes(self,metadata):return p.read_bytes()
        cache=self.root/'cache'
        index,report=reconcile(Fake(),cache,'2026-27')
        self.assertEqual(len(index),1)
        with patch.object(Fake,'evidence_bytes',side_effect=AssertionError('redundant download')):
            self.assertEqual((index,report),reconcile(Fake(),cache,'2026-27'))
        # Remove only the derived DB, preserve original bytes and rebuild exactly.
        (cache/'history'/'history.sqlite3').unlink()
        self.assertEqual((index,report),reconcile(Fake(),cache,'2026-27'))

    def test_missing_drive_originals_excluded_even_with_warm_cache(self):
        p,m=self.archive()
        class Fake:
            root='root'
            def find(self,parent,name):return {'id':name}
            def evidence_files(self,parent):return [m]
            def evidence_bytes(self,metadata):return p.read_bytes()
        cache=self.root/'cache'
        index,report=reconcile(Fake(),cache,'2026-27')
        self.assertEqual(len(index),1)
        self.assertEqual(report['receipt_verification'],'current_drive_reconciliation')
        with patch.object(Fake,'evidence_files',return_value=[]):
            index,report=reconcile(Fake(),cache,'2026-27')
            self.assertEqual(index,{})
            self.assertEqual(report['archives'],1)
            self.assertEqual(report['quarantined_pair_observations'],
                             {'original_not_confirmed_in_current_drive_listing':1})
        with patch.object(Fake,'find',return_value=None):
            index,report=reconcile(Fake(),cache,'2026-27')
            self.assertEqual(index,{})
            self.assertEqual(report['archives'],1)
        restored,report=reconcile(Fake(),cache,'2026-27')
        self.assertEqual(len(restored),1)
        self.assertEqual(report['archives'],1)

    def test_unmarked_drive_archive_cannot_supply_scoring(self):
        p,m=self.archive()
        class Fake:
            root='root'
            def find(self,parent,name):return {'id':name}
            def evidence_files(self,parent):return [dict(m,appProperties={})]
            def evidence_bytes(self,metadata):raise AssertionError('unmarked archive must not be downloaded')
        index,report=reconcile(Fake(),self.root/'cache','2026-27')
        self.assertEqual(index,{})
        self.assertEqual(report['unmarked_remote_archives'],1)

    def test_optional_official_difficulty_malformed_does_not_block_scoring(self):
        p=copy.deepcopy(self.payload['pairs'][0])
        p.update(official_home_fdr=[],official_away_fdr={})
        finished=dict(self.fixture,finished=True,team_h_score=1,team_a_score=0)
        result=evaluate({'p':p},[finished],self.boot,self.config)
        self.assertEqual(result['horizons']['0-2d']['fixtures'],1)
        self.assertNotIn('fdr_rank_benchmark',result['horizons']['0-2d'])

    def test_atomic_cache_write_never_replaces_original(self):
        path=self.root/'cache'/'original'
        write_immutable(path,b'original')
        write_immutable(path,b'original')
        with self.assertRaises(ValueError):write_immutable(path,b'other')
        self.assertEqual(path.read_bytes(),b'original')
        self.assertEqual(list(path.parent.iterdir()),[path])

    def test_prior_state_same_key_but_changed_record_is_unverified(self):
        prior={'a':{'value':1},'b':{'value':2},'c':{'value':3}}
        verified={'a':{'value':1},'b':{'value':4},'d':{'value':5}}
        self.assertEqual(unverified_state_entries(prior,verified),2)
        self.assertEqual(unverified_state_entries(prior,prior),0)

    def test_drive_listing_paginates_and_rejects_repeated_tokens(self):
        drive=Drive.__new__(Drive)
        from unittest.mock import Mock
        drive.files=Mock()
        drive.execute=Mock(side_effect=[{'files':[{'id':'a'}],'nextPageToken':'next'}, {'files':[{'id':'b'}]}])
        self.assertEqual(drive.evidence_files('season'),[{'id':'a'},{'id':'b'}])
        self.assertEqual(drive.files.list.call_args.kwargs['pageToken'],'next')
        drive.execute=Mock(return_value={'files':[],'nextPageToken':'loop'})
        with self.assertRaises(ValueError):drive.evidence_files('season')

    def test_reproduction_rejects_duplicated_or_empty_evaluation(self):
        with self.assertRaises(ValueError):reproduce([],self.config)
        with self.assertRaises(ValueError):reproduce([{'fixture_id':1},{'fixture_id':1}],self.config)

    def test_invalid_labels_roll_back_entire_run_and_future_results_rejected(self):
        h=self.database()
        for field,value in (('home_goals',-1),('home_goals',1.5),('home_xg',-2),('kickoff','2027-01-01T00:00:00Z')):
            payload=copy.deepcopy(self.payload);payload['training_matches'][0][field]=value
            p,m=self.archive(payload)
            with self.assertRaises(ValueError):h.ingest(p.read_bytes(),m,'2026-27')
        self.assertEqual(h.report('2026-27')['archives'],0)

    def test_missing_probability_and_incoherent_outcome_never_become_live_evidence(self):
        _,m=self.archive()
        for key,value in (('home_cs',1.1),('home_xg',-1),('home_win',.99),('home_expected_points',3.9)):
            pair=copy.deepcopy(self.payload['pairs'][0]);pair['new'][key]=value
            self.assertEqual(pair_reason(pair,self.payload,m),'invalid_original_prediction')

    def test_logically_corrupted_database_fails_hash_checks(self):
        p,m=self.archive();h=self.database();h.ingest(p.read_bytes(),m,'2026-27')
        with h.db:h.db.execute('UPDATE archives SET payload=?',(encoded(dict(self.payload,extra='tampered')),))
        with self.assertRaises(ValueError):h.verified_index('2026-27')

    def test_transaction_failure_preserves_prior_history(self):
        import sqlite3
        h=self.database();payload=copy.deepcopy(self.payload)
        payload['training_matches']*=2;p,m=self.archive(payload)
        with self.assertRaises(sqlite3.IntegrityError):h.ingest(p.read_bytes(),m,'2026-27')
        self.assertEqual(h.report('2026-27')['archives'],0)
        self.assertEqual(h.report('2026-27')['distinct_matches'],0)


if __name__=='__main__':unittest.main()
