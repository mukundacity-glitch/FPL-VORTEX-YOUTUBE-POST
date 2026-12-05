import unittest
from datetime import datetime,timedelta,timezone
from fpl_fdr.feature_research import (market_budget,market_observation,congestion,minutes_distribution,expected_points,position_fdr,tactical_rates,EVENT_COUNTS)


class FeatureResearchTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,4,12,tzinfo=timezone.utc)
        self.target=self.now+timedelta(days=2)
    def timed(self,**data):
        t=(self.now-timedelta(hours=1)).isoformat()
        return {**data,'available_at_utc':t,'fetched_at_utc':t,'source_as_of_utc':t}

    def test_market_quota_and_no_stale_prices(self):
        self.assertFalse(market_budget(None,2)['allowed'])
        self.assertFalse(market_budget(4,2,3)['allowed'])
        self.assertEqual(market_budget(10,2,3)['remaining_after'],8)
        t=(self.now-timedelta(minutes=4)).isoformat()
        r={'available_at_utc':t,'fetched_at_utc':t,'source_as_of_utc':t,'probabilities':[.4,.3,.3,.5]}
        self.assertEqual(market_observation(r,self.now,self.target,self.target),r['probabilities'])
        self.assertIsNone(market_observation(r,self.now+timedelta(hours=1),self.target,self.target))

    def test_congestion_requires_complete_coverage_and_ignores_international(self):
        ev=[self.timed(match_id='1',club='ABC',kickoff=(self.now-timedelta(days=1)).isoformat(),competition='PL',venue='H',distance_km=0,source='verified'),
            self.timed(match_id='2',club='ABC',kickoff=self.now.isoformat(),competition='INTERNATIONAL',venue='A',distance_km=10,source='verified')]
        self.assertFalse(congestion(ev,[],'ABC',self.target,self.now)['available'])
        cov=[self.timed(coverage_id='1',club='ABC',from_utc=(self.target-timedelta(days=28)).isoformat(),through_utc=self.target.isoformat(),source='verified')]
        result=congestion(ev,cov,'ABC',self.target,self.now)
        self.assertEqual(result['rest_days'],3)
        self.assertEqual(result['matches_7d'],1)
        self.assertIsNone(result['fatigue_coefficient'])

    def test_minutes_includes_nonappearance_and_rejects_missing_coverage(self):
        rows=[self.timed(fixture_id=str(i),player_uid='p',kickoff=(self.now-timedelta(days=7*(i+1))).isoformat(),
                        minutes=90 if i%2 else 0,started=bool(i%2),membership_verified=True,coverage_verified=True) for i in range(6)]
        base=minutes_distribution(rows,'p',self.now)
        adjusted=minutes_distribution(rows,'p',self.now,availability=.5)
        self.assertTrue(base['available'])
        self.assertAlmostEqual(base['expected_minutes']/2,adjusted['expected_minutes'])
        self.assertAlmostEqual(base['start_probability']/2,adjusted['start_probability'])
        rows[0]['coverage_verified']=False
        self.assertFalse(minutes_distribution(rows,'p',self.now)['available'])

    def test_expected_points_uses_explicit_joint_events_and_rules(self):
        # Synthetic test rules only; not a claim about official season rules.
        t=dict(appearance_short=1,appearance_long=2,appearance_threshold=60,goal=6,assist=3,
               clean_sheet=4,save_points=1,saves_per_award=3,penalty_save=5,penalty_miss=-2,
               conceded_points=-1,conceded_per_award=2,yellow_card=-1,red_card=-3,own_goal=-2,
               bonus_multiplier=1,defensive_points=2,defensive_threshold=10)
        rules={'season':'test','source':'synthetic unit test','positions':{'DEF':t}}
        zero=dict.fromkeys(EVENT_COUNTS,0)
        scenarios=[{**zero,'minutes':0,'probability':.25},
                   {**zero,'minutes':90,'probability':.75,'goals':1,'clean_sheet':1,'bonus':2}]
        r=expected_points(scenarios,'DEF',rules,'test')
        self.assertAlmostEqual(r['expected_points'],10.5)
        self.assertFalse(r['calibrated'])
        self.assertEqual(position_fdr(10,2,10),1)
        self.assertEqual(position_fdr(2,2,10),5)
        with self.assertRaises(ValueError):expected_points(scenarios,'DEF',rules,'wrong')
        with self.assertRaises(ValueError):expected_points([{**scenarios[0],'probability':.5}], 'DEF',rules,'test')

    def test_tactical_rates_need_verified_coverage(self):
        rows=[self.timed(fixture_id=str(i),team='ABC',kickoff=(self.now-timedelta(days=i+1)).isoformat(),minutes=90,set_piece_xg=.2,
                        open_play_xg=1.,penalty_xg=0,post_shot_xg_against=.8,goals_against=1,coverage_verified=True) for i in range(5)]
        self.assertAlmostEqual(tactical_rates(rows,'ABC',self.now)['per90']['open_play_xg'],1)
        self.assertFalse(tactical_rates(rows[:-1],'ABC',self.now)['available'])


if __name__=='__main__':unittest.main()
