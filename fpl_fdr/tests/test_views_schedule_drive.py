"""Regression tests for annual replacement, view selection and truthful rest."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from fpl_fdr.config import load
from fpl_fdr.drive import Drive
from fpl_fdr.schedule import enrich, validate
from fpl_fdr.views import definitions, eligible
from fpl_fdr.render import page, ordered_teams


class ViewTests(unittest.TestCase):
    def test_rolling_advances_and_truncates_with_official_completion(self):
        p={'events':[{'id':i,'finished':i<14} for i in range(1,39)],'gameweeks':list(range(1,39)),'rows':[]}
        self.assertEqual(definitions(p,load()['presentation'])[1]['weeks'],list(range(14,22)))
        for event in p['events']:event['finished']=event['id']<37
        self.assertEqual(definitions(p,load()['presentation'])[1]['weeks'],[37,38])
        for event in p['events']:event['finished']=True
        self.assertEqual(definitions(p,load()['presentation'])[1]['weeks'],[])

    def test_season_order_ignores_completed_and_blanks_not_easy(self):
        p={'teams':[{'id':1,'name':'A'},{'id':2,'name':'B'},{'id':3,'name':'C'}], 'rows':[
            {'team_id':1,'gameweek':1,'overall_fdr':1,'finished':True},
            {'team_id':1,'gameweek':2,'overall_fdr':5,'finished':False},
            {'team_id':2,'gameweek':2,'overall_fdr':2,'finished':False}]}
        self.assertEqual([t['id'] for t in ordered_teams(p,[1,2],'season')],[2,1,3])
        self.assertEqual(len(eligible(p['rows'],'season')),2)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.c=load()['schedule'];self.teams=[{'id':1,'short_name':'AAA'}]
        self.fixtures=[{'id':1,'team_h':1,'team_a':2,'kickoff_time':'2026-12-01T20:00:00Z','finished':True},
                       {'id':2,'team_h':1,'team_a':3,'kickoff_time':'2026-12-05T15:00:00Z','finished':False}]
        self.row={'fixture_id':2,'team_id':1,'kickoff':'2026-12-05T15:00:00Z'}

    def test_international_does_not_reset_whole_club_rest(self):
        event={'id':'test','type':'INTERNATIONAL','team_codes':['AAA'],'start_utc':'2026-12-04T20:00:00Z','source':'test-only'}
        rows=enrich([dict(self.row)],self.fixtures,self.teams,{'events':[event]},self.c)
        self.assertAlmostEqual(rows[0]['rest_days'],91/24)
        self.assertFalse(rows[0]['short_rest'])
        self.assertIn('PL-only',rows[0]['rest_basis'])

    def test_cup_interval_and_complete_coverage(self):
        event={'id':'test','type':'EUROPE','team_codes':['AAA'],'start_utc':'2026-12-03T20:00:00Z','venue':'A','source':'test-only'}
        data={'as_of_utc':'2026-12-04T00:00:00Z','events':[event],'complete_club_coverage':[{'team_code':'AAA','from_utc':'2026-12-01T00:00:00Z','through_utc':'2026-12-06T00:00:00Z','source':'test-only'}]}
        validate(data,self.teams,self.c)
        row=enrich([dict(self.row)],self.fixtures,self.teams,data,self.c)[0]
        self.assertTrue(row['short_rest']);self.assertAlmostEqual(row['rest_days'],43/24)
        self.assertEqual(row['rest_basis'],'all club competitions')
        data['events'][0]['team_codes']=['NOT_A_CODE']
        with self.assertRaises(ValueError):validate(data,self.teams,self.c)

    def test_undated_fixture_never_invents_recovery(self):
        self.fixtures.append({'id':3,'team_h':1,'team_a':4,'kickoff_time':None,'finished':False})
        row=enrich([dict(self.row)],self.fixtures,self.teams,{},self.c)[0]
        self.assertIsNone(row['rest_days'])


class AnnualDriveTests(unittest.TestCase):
    def fake(self):
        drive=Drive.__new__(Drive);drive.year='2026';drive.root='root';drive.files=Mock();drive.folder=Mock(return_value='annual')
        drive.upload=Mock(side_effect=lambda parent,path:{'id':path.name,'name':path.name})
        drive.find=Mock(return_value=None);drive.execute=Mock()
        return drive

    def test_stable_annual_folder_and_names_on_repeat_runs(self):
        d=self.fake()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'02-rolling-8.html').write_text('new');(out/'state.json').write_text('{}')
            first=d.publish(out,'2026-27',out/'state.json');second=d.publish(out,'2026-27',out/'state.json')
            self.assertEqual(first['folder_id'],second['folder_id'])
            self.assertEqual(d.folder.call_args.args,('root','2026'))
            self.assertEqual([r['name'] for r in first['files']],[r['name'] for r in second['files']])

    def test_publication_receipt_covers_final_run_summary(self):
        import hashlib
        d=self.fake()
        d.upload.side_effect=lambda parent,path:{'id':path.name,'name':path.name,
                                               'md5Checksum':hashlib.md5(path.read_bytes()).hexdigest()}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/'state.json').write_text('{}')
            summary={'status':'generated','season':'2026-27'}
            (out/'run_summary.json').write_text(json.dumps(summary))
            result=d.publish(out,'2026-27',out/'state.json',summary_report=summary)
            self.assertEqual(summary['status'],'delivered')
            receipt=next(r for r in result['files'] if r['name']=='run_summary.json')
            self.assertEqual(receipt['md5Checksum'],hashlib.md5((out/'run_summary.json').read_bytes()).hexdigest())
            names=[c.args[1].name for c in d.upload.call_args_list]
            self.assertEqual(names.count('run_summary.json'),1)
            self.assertEqual(names[-1],'publication.json')

    def test_failed_final_receipt_does_not_report_local_delivery(self):
        d=self.fake()
        def upload(parent,path):
            if path.name=='publication.json':
                raise RuntimeError('simulated final receipt failure')
            return {'id':path.name,'name':path.name}
        d.upload.side_effect=upload
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'state.json').write_text('{}')
            summary={'status':'generated','season':'2026-27'}
            with self.assertRaises(RuntimeError):
                d.publish(out,'2026-27',out/'state.json',summary_report=summary)
            self.assertEqual(summary['status'],'generated')
            self.assertEqual(json.loads((out/'run_summary.json').read_text())['status'],'generated')

    def test_failed_upload_does_not_trash_prior_pages(self):
        d=self.fake();d.upload.side_effect=RuntimeError('simulated upload failure')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'a.html').write_text('new');(out/'state.json').write_text('{}')
            with self.assertRaises(RuntimeError):d.publish(out,'2026-27',out/'state.json')
        d.files.update.assert_not_called()
