"""Regression checks for the actual forward evidence gate."""
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from fpl_fdr.config import load
from fpl_fdr.forward import advance, archive_file, evaluate, fingerprint, paired_records
from fpl_fdr.probabilities import score_matrix, summary


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.config=load()
        self.deadline=datetime(2026,12,5,11,tzinfo=timezone.utc)
        self.boot={'events':[{'id':14,'deadline_time':self.deadline.isoformat()}]}
        self.fixture={'id':101,'event':14,'team_h':1,'team_a':2,'finished':False,
                      'kickoff_time':(self.deadline+timedelta(hours=4)).isoformat()}
        self.base={'101':{'prediction':summary(score_matrix(1.5,1.0,0,self.config['probability']))}}
        self.new={'101':{'prediction':summary(score_matrix(1.6,0.9,0,self.config['probability']))}}

    def pair(self,days):
        return paired_records([self.fixture],self.boot,self.base,self.new,
                              self.deadline-timedelta(days=days),self.config)

    def test_archive_is_content_addressed_and_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,digest=archive_file(Path(tmp),'2026-27',self.deadline,{'pairs':self.pair(1)})
            raw=gzip.decompress(path.read_bytes())
            self.assertEqual(digest,hashlib.sha256(raw).hexdigest())
            self.assertEqual(len(json.loads(raw)['pairs']),1)
            self.assertIn(digest[:20],path.name)

    def test_no_post_deadline_or_started_predictions(self):
        self.assertEqual(self.pair(0),[])
        self.assertEqual(self.pair(-1),[])
        self.fixture['started']=True
        self.assertEqual(self.pair(1),[])

    def test_horizon_latest_and_rescheduling(self):
        first=advance({},self.pair(2))
        next_=advance({'paired_forecast_index':first},self.pair(1)+self.pair(5))
        self.assertEqual(len(next_),2)
        self.assertEqual(next(k for k in next_.values() if k['horizon']=='0-2d')['as_of_utc'],
                         (self.deadline-timedelta(days=1)).isoformat())
        self.fixture.update(finished=True,team_h_score=1,team_a_score=0)
        report=evaluate(next_,[self.fixture],self.boot,self.config)
        self.assertEqual(report['horizons']['0-2d']['fixtures'],1)
        self.assertEqual(report['horizons']['2-7d']['fixtures'],1)
        self.assertFalse(report['promotion_passed'])
        self.fixture['kickoff_time']=(self.deadline+timedelta(days=2)).isoformat()
        report=evaluate(next_,[self.fixture],self.boot,self.config)
        self.assertEqual(report['excluded_rescheduled_or_invalid'],2)
        self.assertFalse(report['promotion_passed'])

    def test_model_change_not_pooled_and_design_change_is(self):
        original=fingerprint(self.config)
        self.config['presentation']['width']=100
        self.assertEqual(fingerprint(self.config),original)
        self.config['strength']['half_life_days']=60
        self.assertNotEqual(fingerprint(self.config),original)

    def test_empty_evidence_never_promotes(self):
        report=evaluate({},[],self.boot,self.config)
        self.assertFalse(report['promotion_passed'])
        self.assertEqual(report['horizons']['0-2d']['fixtures'],0)

    def test_clear_forward_gain_can_pass_but_only_both_horizons(self):
        fixtures=[];events=[];index={}
        for gw in range(1,11):
            cutoff=self.deadline+timedelta(days=7*gw)
            events.append({'id':gw,'deadline_time':cutoff.isoformat()})
            for n in range(10):
                fid=gw*100+n
                f={'id':fid,'event':gw,'team_h':1,'team_a':2,'finished':False,
                   'kickoff_time':(cutoff+timedelta(hours=4)).isoformat()}
                base={str(fid):{'prediction':summary(score_matrix(2,2,0,self.config['probability']))}}
                new={str(fid):{'prediction':summary(score_matrix(.1,.1,0,self.config['probability']))}}
                for days in (1,5):
                    records=paired_records([f],{'events':events},base,new,cutoff-timedelta(days=days),self.config)
                    index=advance({'paired_forecast_index':index},records)
                fixtures.append(dict(f,finished=True,team_h_score=0,team_a_score=0))
        report=evaluate(index,fixtures,{'events':events},self.config)
        self.assertTrue(report['promotion_passed'])
        near={k:v for k,v in index.items() if v['horizon']=='0-2d'}
        self.assertFalse(evaluate(near,fixtures,{'events':events},self.config)['promotion_passed'])
