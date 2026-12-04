"""Provenance boundaries: corrupted bytes, duplicates, revisions and identities."""
import copy
import gzip
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fpl_fdr import data_manifest as dm
from fpl_fdr.config import load


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root/'input.json'
        self.path.write_text('[{"id":1,"xg":0.4,"probability":0.3}]')
        self.source = {'id':'owned', 'url':'https://example.test/data', 'license':'test fixture only',
                       'usage':{'ingest_allowed':True,'evidence':'synthetic unit-test payload'},
                       'schema':{'required':{'id':['integer'],'xg':['number']},'primary_key':['id'],
                                 'nonnegative':['xg'],'probabilities':['probability']}}

    def ingest(self, **kw):
        args=dict(expected_sha256=dm.digest(self.path.read_bytes()), observed_at='2026-12-04T12:00:00Z')
        args.update(kw)
        return dm.ingest(self.path,self.source,self.root/'store',**args)

    def test_registry_preserves_config_pins_and_all_consumers_exist(self):
        sources = dm.load_registry()['sources']
        source = next(s for s in sources if s['id']=='vortex_incumbent')
        self.assertEqual(source['url'],load()['source']['vortex_url'])
        self.assertEqual(source['sha256'],load()['source']['vortex_sha256'])
        root=Path(__file__).parents[2]
        for item in sources:
            self.assertFalse(item['usage']['ingest_allowed'])
            for consumer in item['consumer_paths']:
                self.assertTrue((root/consumer).is_file(),consumer)

    def test_schema_rejects_invalid_rows(self):
        for rows in [[{'id':True,'xg':0.1,'probability':.3}],
                     [{'id':1,'xg':-.1,'probability':.3}],
                     [{'id':1,'xg':.1,'probability':1.1}],
                     [{'id':1,'xg':float('nan'),'probability':.1}],
                     [{'xg':.1}],
                     [{'id':1,'xg':.1,'probability':.3}]*2]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):dm.validate_rows(rows,self.source['schema'])

    def test_permission_and_checksum_fail_before_writes(self):
        self.source['usage']['ingest_allowed']=False
        with self.assertRaises(ValueError):self.ingest()
        self.source['usage']['ingest_allowed']=True
        with self.assertRaises(ValueError):self.ingest(expected_sha256='0'*64)
        self.assertFalse((self.root/'store').exists())

    def test_incremental_idempotency_revisions_and_cross_source_dedup(self):
        a=self.ingest(); self.assertEqual(a,self.ingest())
        self.source['id']='second'
        b=self.ingest()
        self.assertEqual(a['blob'],b['blob'])
        self.path.write_text('[{"id":1,"xg":0.9,"probability":0.3}]')
        c=self.ingest(observed_at='2026-12-04T13:00:00Z')
        self.assertNotEqual(b['blob'],c['blob'])
        self.assertTrue((self.root/'store'/a['blob']).exists())
        with sqlite3.connect(self.root/'store/observations.sqlite3') as con:
            self.assertEqual(con.execute('SELECT count(*) FROM observations').fetchone()[0],3)
        self.assertFalse(c['point_in_time_safe'])

    def test_corrupted_store_never_accepted(self):
        receipt=self.ingest()
        (self.root/'store'/receipt['blob']).write_bytes(b'corrupt')
        with self.assertRaises(ValueError):self.ingest()

    def test_timestamps_and_credential_urls_fail_closed(self):
        for stamp in ['2026-12-04T12:00:00','invalid']:
            with self.assertRaises(ValueError):self.ingest(observed_at=stamp)
        with self.assertRaises(ValueError):self.ingest(source_as_of='2026-12-05T12:00:00Z')
        for url in ['https://x.test/?apiKey=secret','https://user:pass@x.test/','file:///tmp/input']:
            self.source['url']=url
            with self.assertRaises(ValueError):self.ingest()

    def test_nested_tables_gzip_semantic_duplicates_and_leak_fields(self):
        self.path.write_text('{"players":[{"id":1,"xP":4,"date":"2026-12-01"},{"id":1,"xP":4,"date":"2026-12-01"}]}')
        other=self.root/'same.json.gz';other.write_bytes(gzip.compress(self.path.read_bytes()))
        first=dm.inspect_file(self.path); second=dm.inspect_file(other)
        for row in [first,second]:row.update(repository='test',path=Path(row['path']).name)
        dm.mark_duplicates([first,second])
        self.assertEqual(second['duplicate_of'],'test:input.json')
        self.assertEqual(first['tables'][0]['duplicate_rows'],1)
        self.assertEqual(first['tables'][0]['forbidden_forecasting_features'],['xP'])
        self.assertEqual(first['tables'][0]['date_min'],'2026-12-01')

    def test_ragged_csv_and_nonfinite_json_rejected(self):
        path=self.root/'bad.csv';path.write_text('id,xg\n1,2,3\n')
        with self.assertRaises(ValueError):dm.inspect_file(path)
        self.path.write_text('[{"x":NaN}]')
        with self.assertRaises(ValueError):dm.inspect_file(self.path)

    def test_sqlite_inventory_does_not_modify_source(self):
        path=self.root/'db.sqlite'
        with sqlite3.connect(path) as con:
            con.execute('CREATE TABLE "odd table" (id INTEGER)');con.execute('INSERT INTO "odd table" VALUES (1)')
        before=path.read_bytes(); result=dm.inspect_file(path)
        self.assertEqual(result['record_count'],1)
        self.assertEqual(before,path.read_bytes())

    def test_canonical_ids_survive_season_local_id_changes(self):
        boot={'teams':[{'id':1,'code':3,'name':'Club','short_name':'CLB'},{'id':2,'code':4,'name':'Other','short_name':'OTH'}],
              'events':[{'id':1,'deadline_time':'2026-08-01T12:00:00Z'}],
              'elements':[{'id':1,'code':100,'team':1,'element_type':3}]}
        fixtures=[{'id':1,'team_h':1,'team_a':2,'event':1,'kickoff_time':None}]
        a=dm.canonical_ids(boot,fixtures,'2026-27','2026-08-01T00:00:00Z')
        new=copy.deepcopy(boot);new['elements'][0]['id']=55
        b=dm.canonical_ids(new,fixtures,'2027-28','2027-08-01T00:00:00Z')
        self.assertEqual(a['players'][0]['player_uid'],b['players'][0]['player_uid'])
        self.assertNotEqual(a['fixtures'][0]['fixture_uid'],b['fixtures'][0]['fixture_uid'])
        self.assertIsNone(a['players'][0]['valid_from'])
        fixtures[0]['team_a']=99
        with self.assertRaises(ValueError):dm.canonical_ids(boot,fixtures,'2026-27','2026-08-01T00:00:00Z')

    def test_inventory_cli_has_no_network_or_pipeline_dependency(self):
        target=self.root/'report.json'
        with patch('sys.argv',['data_manifest','--input',str(self.path),'--output',str(target)]),patch('requests.sessions.Session.request',side_effect=AssertionError('network forbidden')):
            self.assertEqual(dm.main(),0)
        self.assertFalse(json.loads(target.read_text())['prediction_changes'])

    def test_cli_never_overwrites_input(self):
        before=self.path.read_bytes()
        with patch('sys.argv',['data_manifest','--input',str(self.path),'--output',str(self.path)]), self.assertRaises(SystemExit):dm.main()
        self.assertEqual(self.path.read_bytes(),before)

    def test_survey_records_immutable_refs_and_preserves_sources(self):
        from fpl_fdr.inventory import survey
        root=self.root/'checkout'/'owned';root.mkdir(parents=True)
        (root/'.provenance.json').write_text(json.dumps({'repository':'owner/repo','commit':'a'*40,'snapshot_timestamp':'2026-12-04T12:00:00Z'}))
        source=root/'data.json';source.write_bytes(self.path.read_bytes())
        before=source.read_bytes();report=survey(root.parent)
        self.assertEqual(source.read_bytes(),before)
        self.assertEqual(report['files'][0]['source_commit'],'a'*40)
        self.assertIn('/blob/'+'a'*40,report['files'][0]['source_url'])
        self.assertFalse(report['raw_data_copied'])
