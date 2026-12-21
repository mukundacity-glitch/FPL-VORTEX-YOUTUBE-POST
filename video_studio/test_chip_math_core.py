import unittest
import numpy as np
from video_studio.chip_math_core import appearance_scenarios,chip_scores,joint_schedule,plan_reference_chips

P=np.array([1,1]+[2]*5+[3]*5+[4]*3)
E=np.array([5,2,6,5,4,3,1,10,9,8,7,2,6,5,1.],float)
S=tuple(range(15))

class ChipMathTests(unittest.TestCase):
    def test_all_play(self):
        a=np.ones((15,4),bool); p=np.tile(E[:,None],(1,4)); r=chip_scores(P,E,S,a,p)
        np.testing.assert_allclose(r['bboost']-r['normal'],sum(E[i] for i in r['bench']))
        np.testing.assert_allclose(r['3xc']-r['normal'],E[r['captain']])
    def test_vice_fallback(self):
        a=np.ones((15,2),bool); p=np.tile(E[:,None],(1,2)); r=chip_scores(P,E,S,a,p)
        c,v=r['captain'],r['vice'];a[c]=False;p[c]=0;a[v,1]=False;p[v,1]=0
        t=chip_scores(P,E,S,a,p)
        np.testing.assert_allclose(t['3xc']-t['normal'],[E[v],0])
    def test_net_bb(self):
        a=np.ones((15,1),bool);p=E[:,None].copy();r=chip_scores(P,E,S,a,p)
        a[0]=False;p[0]=0;t=chip_scores(P,E,S,a,p)
        self.assertAlmostEqual(float((r['bboost']-r['normal'])[0]-(t['bboost']-t['normal'])[0]),E[1])
    def test_formation(self):
        e=E.copy();e[5]=.1;e[6]=.05;e[11]=3;e[14]=4
        a=np.ones((15,1),bool);p=e[:,None].copy();r=chip_scores(P,e,S,a,p)
        xi=set(S)-set(r['bench']);d=min(i for i in xi if P[i]==2);a[d]=False;p[d]=0;t=chip_scores(P,e,S,a,p)
        self.assertTrue(any(abs(float(t['normal'][0]-r['normal'][0]+e[d])-e[i])<1e-8 for i in r['bench'] if P[i]==2))
    def test_double_blank(self):
        fs=[[dict(gw=1,fixture_id=1,appearance_probability=.5,estimated_xpts=2.),dict(gw=1,fixture_id=2,appearance_probability=1.,estimated_xpts=3.)],[]]
        a,p=appearance_scenarios(fs,[1,2],4096,1);aa,pp=appearance_scenarios(fs,[1,2],4096,1)
        np.testing.assert_array_equal(a,aa);np.testing.assert_array_equal(p,pp)
        self.assertTrue(a[0,0].all());self.assertAlmostEqual(p[0,0].mean(),5.,delta=.15);self.assertFalse(a[1].any())
    def test_invalid_probability(self):
        with self.assertRaises(ValueError): appearance_scenarios([[dict(gw=1,fixture_id=1,appearance_probability=0.,estimated_xpts=2.)]],[1])
    def test_persistence(self):
        def move(off,roster):return roster
        def rebuild(off,chip):return (1,) if chip=='wildcard' else (2,)
        def score(off,squad):
            x=0 if squad==(0,) else 10 if squad==(1,) else 13
            return {'normal':np.array([x]),'bboost':np.array([x+(7 if squad==(1,) else 1)]),'3xc':np.array([x+2])}
        result=joint_schedule([1,2,3],(0,),{'wildcard':(1,1),'freehit':(2,2),'bboost':(3,3),'3xc':None},score,move,rebuild)
        self.assertEqual([p[1] for p in result[4]],['wildcard','freehit','bboost'])
        self.assertEqual(result[4][1][-1],(1,));self.assertEqual(result[0],40.)
    def test_illegal_squad(self):
        with self.assertRaises(ValueError):chip_scores(P,E,S[:-1],np.ones((15,1),bool),E[:,None])
    def test_reference_plan(self):
        players=[{'id':i+1,'element_type':int(P[i]),'team':i//3,'now_cost':50} for i in S]
        weeks=[37,38];values=[[float(E[i])]*2 for i in S]
        fixtures=[[dict(gw=w,fixture_id=w,appearance_probability=1.,estimated_xpts=float(E[i])) for w in weeks] for i in S]
        def solve(*a,**k):return list(S),[],[]
        r=plan_reference_chips(players,fixtures,values,weeks,{c:[(37,38)] for c in ('wildcard','freehit','3xc','bboost')},solve,S,S,draws=128)
        self.assertEqual(r['horizon'],weeks);self.assertEqual(len(r['schedule']),2)
        self.assertAlmostEqual(r['joint_gain']['xpts'],sum(E[i] for i in chip_scores(P,E,S,np.ones((15,1),bool),E[:,None])['bench'])+10)

if __name__=='__main__':unittest.main()
