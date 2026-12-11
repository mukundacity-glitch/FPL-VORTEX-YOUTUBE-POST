import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from IntroScene4K import frame_state, manager_id, timeline, text_cues, verified_manager, ease, fmt

CFG = json.loads(Path(__file__).with_name('intro_config.json').read_text())

class IntroTests(unittest.TestCase):
    def test_all_boundaries(self):
        starts = timeline(CFG)
        self.assertEqual(starts, [0,240,540,900,1260,1680,2040,2400])
        for i in range(7):
            self.assertEqual(frame_state(starts[i],CFG)[0],i)
            self.assertEqual(frame_state(starts[i+1]-1,CFG)[0],i)
            self.assertGreater(frame_state(starts[i],CFG)[1],0)
            self.assertEqual(frame_state(starts[i]+17,CFG)[1],1)
    def test_frame_end_rejected(self):
        for frame in (-1,2400,True):
            with self.assertRaises(ValueError):frame_state(frame,CFG)
    def test_manager_override(self):
        with patch.dict(os.environ,{'FPL_MANAGER_ID':'17'}):
            self.assertEqual(manager_id(CFG),17)
            self.assertEqual(manager_id(CFG,'18'),18)
        for v in ('-1','abc',True,'0'):
            with self.assertRaises(ValueError):manager_id(CFG,v)
    def test_unverified_manager_and_mismatch(self):
        p={'meta':{'season':'test','gameweek':3}}
        self.assertIsNone(verified_manager(p,17))
        p['manager_state']={'verified':True,'manager_id':18,'season':'test','gameweek':3,'squad_player_ids':list(range(1,16))}
        with self.assertRaises(ValueError):verified_manager(p,17)
        self.assertIs(verified_manager(p,18),p['manager_state'])
        p['manager_state']['gameweek']=4
        with self.assertRaises(ValueError):verified_manager(p,18)
    def test_timing_and_dynamic_script(self):
        p={'meta':{'gameweek':23},'captaincy':{'ranking':[{'player':'Fixture Test','xPts':7.8}]}}
        r=text_cues(p,CFG,18,None)
        self.assertIn('23',r['cues'][0]['text']); self.assertIn('Fixture Test',r['cues'][1]['text']); self.assertIn('7.8',r['cues'][1]['text'])
        self.assertEqual(r['end_marker']['sample_48k'],1920000)
        self.assertFalse(r['audio_verified'])
        self.assertEqual(len(r['speech_events']),10)
        for a,b in zip(r['speech_events'],r['speech_events'][1:]):
            self.assertEqual(a['end_frame_exclusive'],b['start_frame'])
        for event in r['speech_events']:
            self.assertEqual(event['start_frame']*800,event['start_sample_48k'])
    def test_roadmap(self):
        for start in (2040,2130,2220,2310):
            self.assertEqual(ease(start-1,start,18),0)
            self.assertGreater(ease(start,start,18),0)
            self.assertEqual(ease(start+17,start,18),1)
    def test_missing_zero_signed(self):
        self.assertEqual(fmt(None),'N/A'); self.assertEqual(fmt(0,0),'0'); self.assertEqual(fmt(-97.9,1,'%',True),'-97.9%')
        with self.assertRaises(ValueError):fmt(float('nan'))

if __name__=='__main__':unittest.main()
