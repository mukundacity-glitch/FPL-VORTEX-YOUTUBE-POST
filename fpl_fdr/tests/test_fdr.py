"""Numerical, feed-failure and publication-contract regression tests."""
import io
import json
import math
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

from fpl_fdr import availability, calendar, odds
from fpl_fdr.assets import data_uri
from fpl_fdr.config import load
from fpl_fdr.excel import export, column
from fpl_fdr.feeds import Client, fixtures as validate_fixtures
from fpl_fdr.pipeline import archived_report, forecasts, season_of, run
from fpl_fdr.probabilities import band, calibrated, calibrator, score_matrix, summary
from fpl_fdr.strength import fit


class ProbabilityTests(unittest.TestCase):
    def setUp(self):
        self.c = load()

    def test_dc_conserves_mass_and_marginals(self):
        for h,a in ((.2,5),(1.6,1.2),(4,4)):
            m = score_matrix(h,a,-.12,self.c['probability'])
            s = summary(m)
            self.assertGreaterEqual(m.min(),0)
            self.assertAlmostEqual(m.sum(),1)
            self.assertAlmostEqual(s['home_xg'],h,places=5)
            self.assertAlmostEqual(s['home_cs'],math.exp(-a),places=5)
            self.assertLessEqual(s['home_expected_points'],3)

    def test_calibration_coherent_joint_distribution(self):
        m = score_matrix(1.8,1.1,-.1,self.c['probability'])
        new = calibrated(m,{'slope':.7,'intercept':.2},self.c['probability'])
        self.assertAlmostEqual(new.sum(),1)
        self.assertFalse(np.allclose(m,new))
        s = summary(new)
        self.assertAlmostEqual(s['home_win']+s['draw']+s['away_win'],1)

    def test_power_devig_and_bad_prices(self):
        self.assertAlmostEqual(odds.devig([2.2,3.2,3.4]).sum(),1)
        np.testing.assert_allclose(odds.devig([2,2]),[.5,.5])
        for bad in ([1,3],[float('nan'),3]):
            with self.assertRaises(ValueError):odds.devig(bad)
        self.assertGreater(odds.weight(1,self.c['market']),odds.weight(30,self.c['market']))

    def test_calibration_small_sample_is_identity(self):
        value = calibrator([.3]*10,[0,1]*5,self.c['calibration'],1e-8)
        self.assertEqual(value['slope'],1)
        self.assertEqual(value['intercept'],0)

    def test_rating_absolute_boundaries(self):
        thresholds = self.c['probability']['attack_thresholds']
        self.assertEqual(band(2.,thresholds),1)
        self.assertEqual(band(.9,thresholds),5)


class StrengthTests(unittest.TestCase):
    def test_prior_shrinkage_and_future_exclusion(self):
        c = load()['strength'];now=datetime(2026,12,4,tzinfo=timezone.utc)
        empty=fit([],now,[1,2],c,'2026-2027')
        self.assertTrue(np.isfinite(empty.covariance).all())
        record={'kickoff':(now+timedelta(days=1)).isoformat(),'home':1,'away':2,'season':'2026-2027','home_goals':9,'away_goals':0,'home_xg':9.,'away_xg':0.,'red_card':False}
        unseen=fit([record],now,[1,2],c,'2026-2027')
        np.testing.assert_array_equal(empty.theta,unseen.theta)
        record['kickoff']=(now-timedelta(days=10)).isoformat()
        fitted=fit([record],now,[1,2],c,'2026-2027')
        self.assertGreater(fitted.rates(1,2)[0],empty.rates(1,2)[0])
        self.assertLess(fitted.rates(1,2)[0],9)


class FeedTests(unittest.TestCase):
    def test_invalid_payload_does_not_replace_last_good(self):
        c=load()['source'];c['ttl_seconds']['fixtures']=0
        with tempfile.TemporaryDirectory() as tmp:
            client=Client(Path(tmp),c)
            validator=lambda data: validate_fixtures(data)
            valid=[{'id':1,'team_h':1,'team_a':2,'event':1,'finished':False,'kickoff_time':None}]
            client.request=lambda *a,**k:valid
            first=client.feed('fixtures','https://example.test','fixtures',validator)
            client.now+=timedelta(seconds=2)
            client.request=lambda *a,**k:[]
            fallback=client.feed('fixtures','https://example.test','fixtures',validator)
            self.assertTrue(fallback.stale)
            self.assertEqual(first.as_of_utc,fallback.as_of_utc)
            self.assertEqual(fallback.data,valid)

    def test_season_uses_deadlines(self):
        self.assertEqual(season_of({'events':[{'deadline_time':'2031-08-10T12:00:00Z'}]}),'2031-32')

    def test_replay_cannot_publish_or_backdate_live_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'cannot publish'):
                run(Path(tmp)/'out',Path(tmp)/'cache',snapshot=Path(tmp)/'snapshot',publish=True)

    def test_archived_report_rejects_post_deadline_prediction(self):
        previous={'forecast_ledger':{'1':{'as_of_utc':'2026-12-05T13:00:00+00:00','prediction':{}}}}
        fixture=[{'id':1,'event':14,'finished':True,'kickoff_time':'2026-12-05T15:00:00Z'}]
        boot={'events':[{'id':14,'deadline_time':'2026-12-05T11:00:00Z'}]}
        report = archived_report(previous,fixture,boot,load())
        self.assertEqual(report['scored_fixtures'], 0)
        self.assertEqual(report['excluded_identity_or_legacy'], 1)
        self.assertIsNone(report['metrics'])


class CalendarTests(unittest.TestCase):
    def test_double_blank_and_unassigned_not_filtered_away(self):
        teams=[{'id':1,'name':'A'},{'id':2,'name':'B'}]
        events=[{'id':1},{'id':2}]
        games=[{'id':1,'team_h':1,'team_a':2,'event':1},{'id':2,'team_h':2,'team_a':1,'event':1},{'id':3,'team_h':1,'team_a':2,'event':None}]
        rows=calendar.build(teams,events,games,{},'2026-12-04T12:00:00+00:00')
        self.assertEqual(rows[0]['gw_type'],'double')
        self.assertEqual(rows[1]['gw_type'],'blank')
        self.assertEqual(rows[1]['schedule_confidence'],'provisional')
        self.assertEqual(rows[0]['reason_code'],'OTHER')


class EndToEndTests(unittest.TestCase):
    def test_saved_official_payload_to_rows_and_excel(self):
        saved=json.loads(Path(__file__).with_name('official_fixture_sample.json').read_text())
        c=load();boot=saved['bootstrap'];games=saved['fixtures']
        state=fit([],datetime(2026,12,4,tzinfo=timezone.utc),[1,2],c['strength'],'2026-2027')
        baseline=[{'fixture_id':games[0]['id'],'model_lambda_home':1.7,'model_lambda_away':1.1}]
        available=availability.estimate(boot,{},c['availability'])
        rows,ledger=forecasts(boot,games,baseline,state,{}, {'selected':'baseline'},[],{},available,c,datetime(2026,12,4,tzinfo=timezone.utc),'2026-12-04T00:00:00+00:00')
        self.assertEqual(len(rows),2)
        self.assertEqual(len({r['key'] for r in rows}),2)
        self.assertAlmostEqual(rows[0]['projected_goals'],1.7,places=5)
        p={'rows':rows,'teams':boot['teams'],'gameweeks':[14],'season':'2026-27','as_of_utc':'2026-12-04','model_version':'test','calendar':[],'backtest':{'selected':'baseline','status':'test'}}
        image=io.BytesIO();Image.new('RGB',(2,2)).save(image,format='PNG')
        a={'badges':{'1':data_uri(image.getvalue()),'2':data_uri(image.getvalue())}}
        presentation=dict(c['presentation'])
        # Use distinct output range names, including empty ranges, for the real five-view contract.
        presentation['ranges']=[[1,38],[1,13],[14,22],[23,31],[32,38]]
        with tempfile.TemporaryDirectory() as tmp:
            # Real payload contains every season event, even when its fixture count is zero.
            p['gameweeks']=list(range(1,39))
            path=export(p,Path(tmp),presentation,a)
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name.endswith('.xml'):ET.fromstring(z.read(name))
                self.assertIn('AVERAGEIFS',z.read('xl/worksheets/sheet1.xml').decode())
                self.assertNotIn('#REF!',z.read('xl/worksheets/sheet1.xml').decode())
                self.assertEqual(len([n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]),9)
                for sheet in (7,8,9):
                    self.assertIn('conditionalFormatting',z.read(f'xl/worksheets/sheet{sheet}.xml').decode())
        self.assertEqual(column(114),'DK')


if __name__=='__main__':unittest.main()
