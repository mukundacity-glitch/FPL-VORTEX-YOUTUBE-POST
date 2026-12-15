import tempfile
import unittest
from pathlib import Path
from PIL import Image
from video_studio.episode_boards import scene_panels, TITLES
from video_studio.episode_video import requested_window, intervals, stage_times, encode_scene, safe_failure_summary
from video_studio.media_packager import run, probe, stream, duration


class EpisodeProductionTests(unittest.TestCase):
    def test_all_twelve_sections_and_missing_evidence(self):
        order=list(TITLES)
        episode={'script_order':order}
        bindings={'reports':{},'next6_xpts':{'rows':[]},'scenes':[
            {'section':k,'sources':[],'player_cards':[],'missing_player_ids':[],
             'ambiguous_players':[]} for k in order]}
        result=scene_panels(episode,bindings)
        self.assertEqual([r['section'] for r in result],order)
        self.assertEqual(result[0]['panels'][0]['type'],'editorial')
        state=next(r for r in result if r['section']=='game_state')
        self.assertEqual(state['panels'][0]['type'],'unavailable')
        next6=next(r for r in result if r['section']=='next6_xpts')
        self.assertEqual(next6['panels'][0]['type'],'report')

    def test_timestamps_and_frame_budget(self):
        self.assertEqual(requested_window({'timing':'00:25–02:25'}),(25,145))
        self.assertIsNone(requested_window({'timing':'when the narration says hello'}))
        with self.assertRaises(ValueError):requested_window({'timing':'02:25–00:25'})
        for fps in (10,30):
            for frames in (1,2,3,10,100,300):
                lengths=intervals(frames/fps,1,fps)
                stages=stage_times(lengths[0],fps,True)
                self.assertAlmostEqual(sum(s[1] for s in stages),frames/fps)
                self.assertEqual(stages[-1][0],1.)
                self.assertTrue(all(t>0 for _,t in stages))

    def test_failure_summary_does_not_disclose_exception_values(self):
        try:
            raise ValueError('private narration or credential')
        except ValueError as exc:
            summary = safe_failure_summary(exc)
        self.assertIn('ValueError', summary)
        self.assertIn('test_episode_production.py:', summary)
        self.assertNotIn('private narration', summary)
        self.assertNotIn('credential', summary)

    def test_real_scene_encode(self):
        class Renderer:
            w,h=160,90
            profile={'fps':10}
            def render(self,section,panel,progress):
                return Image.new('RGB',(self.w,self.h),(round(progress*255),20,60))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); audio=root/'voice.mp3'
            run('ffmpeg','-v','error','-f','lavfi','-i',
                'sine=frequency=440:sample_rate=48000','-t','0.5','-c:a','libmp3lame',str(audio))
            target=encode_scene(Renderer(),'intro',[{'type':'player'}],audio,root/'scene',.8)
            info=probe(target)
            self.assertEqual(stream(info,'video')['width'],160)
            self.assertEqual(stream(info,'video')['height'],90)
            self.assertIsNotNone(stream(info,'audio'))
            self.assertGreaterEqual(duration(info),duration(probe(audio))-.1)
            run('ffmpeg','-v','error','-xerror','-i',str(target),'-f','null','-')
