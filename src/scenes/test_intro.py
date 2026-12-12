import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from IntroScene4K import candidates, displayed_gap, frame_state, manager_id, timeline, text_cues, verified_manager, ease, fmt, spring, status_marker, ROW_STARTS, STEP_STARTS

CFG=json.loads(Path(__file__).with_name('intro_config.json').read_text())
class IntroTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(timeline(CFG),[0,210,540,840,1200])
        for i,(a,b) in enumerate(zip(timeline(CFG),timeline(CFG)[1:])):
            self.assertEqual(frame_state(a,CFG)[0],i)
            self.assertEqual(frame_state(b-1,CFG)[0],i)
        for frame in (-1,1200,True):
            with self.assertRaises(ValueError):frame_state(frame,CFG)
        self.assertEqual(ease(8,0,9),1)
        for start in ROW_STARTS:
            self.assertEqual(spring(start-1,start),0)
            self.assertEqual(spring(start+10,start),1)
        for start in STEP_STARTS:
            self.assertEqual(ease(start-1,start,9),0)
            self.assertEqual(ease(start+8,start,9),1)
    def test_manager_override(self):
        with patch.dict(os.environ,{'FPL_MANAGER_ID':'17'}):
            self.assertEqual(manager_id(CFG),17)
            self.assertEqual(manager_id(CFG,'18'),18)
        for v in ('-1','abc',True,'0'):
            with self.assertRaises(ValueError):manager_id(CFG,v)
    def test_timing_and_dynamic_script(self):
        rows=[dict(player_id=i,player=f'Fixture Test {i}',team='Test club',xPts=8-i/2,npxGI_per90=.5) for i in range(3)]
        payload=dict(meta={'gameweek':23},model_candidates=rows,source_repo={'commit':'test'})
        state=dict(state_scope='public_last_locked',free_transfers=1,bank_gbp_m=.4,available_chips=[])
        r=text_cues(payload,CFG,18,state)
        self.assertEqual(r['frame_count'],1200)
        self.assertEqual(r['fps'],30)
        self.assertEqual(r['end_marker']['sample_48k'],1920000)
        self.assertFalse(r['audio_verified'])
        self.assertEqual(r['model_edge_cutoff']['value'],7)
        self.assertIn('Fixture Test 0',r['speech_events'][1]['text'])
        self.assertEqual([x['start_frame'] for x in r['speech_events']],[0,210,360,540,630,840,930,1020,1110])
        for a,b in zip(r['speech_events'],r['speech_events'][1:]):
            self.assertEqual(a['end_frame_exclusive'],b['start_frame'])
        for e in r['speech_events']:self.assertEqual(e['start_frame']*1600,e['start_sample_48k'])
    def test_ranking_and_rounded_gap_match_export_and_labels(self):
        rows = [dict(player_id=i, xPts=xp, npxGI_per90=.3, minutes_share_pct=mins)
                for i, xp, mins in [(1, 7.006, 70), (2, 7.006, 90), (3, 6.994, 70)]]
        ranked = candidates({'model_candidates':rows})
        self.assertEqual([p['player_id'] for p in ranked], [2, 1, 3])
        self.assertEqual(displayed_gap(ranked), '0.02')
        for row in rows:
            row.update(player='Test', xPts=0, npxGI_per90=0)
        state=dict(free_transfers=1,bank_gbp_m=0)
        payload=dict(meta={'gameweek':1},model_candidates=rows,source_repo={})
        events=text_cues(payload,CFG,18,state)['speech_events']
        self.assertIn('1 free transfer and', events[0]['text'])
        self.assertIn('level', events[3]['text'])
        self.assertNotIn('leads', events[4]['text'])

    def test_flags(self):
        for flag,expected in [('i','INJURED'),('s','SUSPENDED'),('u','UNAVAILABLE'),('a','AVAILABLE')]:
            self.assertEqual(status_marker({'availability_flag':flag})[0],expected)
        for chance in (25,50,75):
            self.assertEqual(status_marker({'availability_flag':'d','chance_of_playing_pct':chance})[0],str(chance)+'%')
    def test_manager_validation(self):
        p={'meta':{'season':'test','gameweek':3}}
        self.assertIsNone(verified_manager(p,17))
        p['manager_state']={'verified':True,'manager_id':18,'season':'test','gameweek':3,'squad_player_ids':list(range(1,16))}
        with self.assertRaises(ValueError):verified_manager(p,17)
        self.assertIs(verified_manager(p,18),p['manager_state'])
        p['manager_state']['gameweek']=4
        with self.assertRaises(ValueError):verified_manager(p,18)
    def test_missing_zero_signed(self):
        self.assertEqual(fmt(None),'N/A')
        self.assertEqual(fmt(0,0),'0')
        self.assertEqual(fmt(-97.9,1,'%',True),'-97.9%')
        with self.assertRaises(ValueError):fmt(float('nan'))
if __name__=='__main__':unittest.main()
