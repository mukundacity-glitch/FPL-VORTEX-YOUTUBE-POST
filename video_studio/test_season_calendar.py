import unittest
import numpy as np
from video_studio.chip_math_core import fixture_calendar, calendar_marker, joint_schedule, plan_reference_chips

class SeasonCalendarTests(unittest.TestCase):
    def test_reassignment(self):
        f=[dict(fixture_id=1,gameweek=16,home_team_id=1,away_team_id=2),dict(fixture_id=2,gameweek=16,home_team_id=1,away_team_id=3)]
        c=fixture_calendar(16,[1,2,3],f,[])
        self.assertEqual(c['weeks'][0]['double'],[1])
        f[1]['gameweek']=17
        c=fixture_calendar(16,[1,2,3],f,[])
        self.assertEqual(c['weeks'][0]['double'],[])
        self.assertEqual(c['weeks'][0]['blank'],[3])
        self.assertEqual(c['weeks'][1]['single'],[1,3])
    def test_pending_assigned(self):
        c=fixture_calendar(16,[1,2],[],[dict(id=1,event=19,team_h=1,team_a=2)])
        self.assertEqual(c['verified_weeks'],[16,17,18])
        self.assertEqual(c['weeks'][3]['pending'],[1,2])
        self.assertEqual(c['weeks'][3]['blank'],[])
        self.assertEqual(calendar_marker(c['weeks'][3]),'TBC')
    def test_unassigned(self):
        c=fixture_calendar(16,[1,2],[],[dict(id=1,event=None,team_h=1,team_a=2)])
        self.assertEqual(c['verified_weeks'],[])
        self.assertTrue(all(r['pending']==[1,2] for r in c['weeks']))
    def test_multiple_chip_sets(self):
        def score(off,s):return {'normal':np.array([0.]),'bboost':np.array([1.]),'3xc':np.array([2.])}
        r=joint_schedule([16,17,18,19],(0,),{'3xc':[(16,17),(18,19)]},score,lambda off,s:s,lambda off,c:(0,))
        self.assertEqual(sum(p[1]=='3xc' for p in r[4]),2)
        self.assertEqual(r[0],4.)
    def test_fh_reset_not_consecutive(self):
        def score(off,s):return {'normal':np.array([10. if s==(1,) else 0.])}
        r=joint_schedule([16,17],(0,),{'freehit':[(16,16),(17,17)]},score,lambda off,s:s,lambda off,c:(1,))
        self.assertEqual(sum(p[1]=='freehit' for p in r[4]),1)
    def test_duplicate_rejected(self):
        f=dict(fixture_id=1,gameweek=38,home_team_id=1,away_team_id=2)
        with self.assertRaises(ValueError):fixture_calendar(38,[1,2],[f,f],[])
    def test_full_season(self):
        P=[1,1]+[2]*5+[3]*5+[4]*3
        E=[5,2,6,5,4,3,1,10,9,8,7,2,6,5,1.]
        S=tuple(range(15))
        players=[{'id':i+1,'element_type':P[i],'team':i//3,'now_cost':50} for i in S]
        weeks=list(range(16,39))
        values=[[float(E[i])]*len(weeks) for i in S]
        fs=[[dict(gw=w,fixture_id=w,appearance_probability=1.,estimated_xpts=float(E[i])) for w in weeks] for i in S]
        r=plan_reference_chips(players,fs,values,weeks,{c:[(16,19),(20,38)] for c in ('wildcard','freehit','3xc','bboost')},lambda *a,**k:(list(S),[],[]),S,S,draws=128,beam_width=8)
        self.assertEqual(r['horizon'],weeks)
        self.assertEqual(len(r['rows']['bboost']),5)
        self.assertEqual(len(r['picks_by_window']['3xc']),2)
        self.assertEqual(len(r['picks_by_window']['bboost']),2)
