import tempfile
import hashlib
import json
from unittest.mock import patch
import unittest
from pathlib import Path
from PIL import Image
from video_studio.episode_boards import scene_panels, TITLES, FIELDS, ranked_rows, row_slot, BoardRenderer
from video_studio.episode_video import requested_window, intervals, stage_times, encode_scene, safe_failure_summary, verify_scene_coverage, boundary_audit, prepare_all_speech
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

    def test_draft_rejects_missing_or_partial_ranked_data(self):
        order=list(TITLES)
        plans=[{'section':s,'panels':[{'type':'editorial'}]} for s in order]
        episode={'script_order':order}
        plan=next(p for p in plans if p['section']=='xg')
        fields=FIELDS['xG']
        rows=[{field:1 for field,_,_ in fields} for i in range(16)]
        plan['panels']=[{'type':'report','source':'xG','data':{'rows':rows}}]
        verify_scene_coverage(episode,plans)
        rows[0][fields[0][0]]=None
        with self.assertRaisesRegex(ValueError,'complete verified rows'):
            verify_scene_coverage(episode,plans)
        rows[0][fields[0][0]]=1
        rows.pop()
        with self.assertRaisesRegex(ValueError,'complete verified rows'):
            verify_scene_coverage(episode,plans)
        plan['panels']=[{'type':'unavailable'}]
        with self.assertRaisesRegex(ValueError,'scene evidence missing'):
            verify_scene_coverage(episode,plans)

    def test_exact_ryan_boundary_audit(self):
        cues=[{'start':0.,'text':'Calvert-'},{'start':.5,'text':'Lewin'},
              {'start':1.,'text':'5.7'},{'start':1.5,'text':'points'}]
        self.assertTrue(boundary_audit('Calvert-Lewin, 5.7 points.',cues)['exact_normalized_text_match'])
        self.assertFalse(boundary_audit('Calvert-Lewin, 5.7 points.',cues[:-1])['exact_normalized_text_match'])
        self.assertFalse(boundary_audit('Calvert-Lewin, 5.7 points.',list(reversed(cues)))['ordered_boundaries'])

    def test_all_chapters_preflight_before_speech(self):
        order=list(TITLES)
        episode={'sections':{section:{'script':'Exact original words.'} for section in order}}
        plans=[{'section':section,'panels':[{'type':'editorial'}]} for section in order]
        roster={'elements':[],'teams':[]}
        with patch('video_studio.episode_video.prepare_voice_review',
                   return_value=('Exact original words.',{'validation_passed':True,'unresolved_count':0})) as prepare:
            result=prepare_all_speech(episode,{'speech_roster':roster},plans)
            self.assertEqual(list(result),order)
            self.assertEqual(prepare.call_count,12)
        with patch('video_studio.episode_video.prepare_voice_review',
                   return_value=('Animation: Show the table.',{'validation_passed':True,'unresolved_count':0})):
            with self.assertRaises(ValueError):
                prepare_all_speech(episode,{'speech_roster':roster},plans)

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

    def test_full_ranked_board_8_left_8_right_with_assets(self):
        self.assertEqual(len({row_slot(i) for i in range(16)}),16)
        self.assertEqual({row_slot(i)[0] for i in range(8)},{160})
        self.assertEqual({row_slot(i)[0] for i in range(8,16)},{1960})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);logo=root/'logo.png';portrait=root/'portrait.png';crest=root/'crest.png'
            for path,color in [(logo,'#FFD900'),(portrait,'#E000FF'),(crest,'#00DFFF')]:
                Image.new('RGBA',(220,220),color).save(path)
            def record(path):
                return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            assets={'players':{str(i):{'portrait':record(portrait),'crest':record(crest)} for i in range(1,17)},
                    'crests':{'3':record(crest)},'generated_assets':False}
            (root/'tokens.json').write_text(json.dumps({'colors':{'navy':'#070D1F','navy_end':'#0B1B3A','gold':'#F5C542'}}))
            font='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf'
            episode={'target_gameweek':16,'render_profile':{'name':'final','width':3840,'height':2160,'fps':30}}
            with patch('video_studio.episode_boards.approved_font',return_value=font):
                renderer=BoardRenderer(episode,{'official_assets':assets,'team_codes':{'1':3}},root,logo)
            for source,fields in FIELDS.items():
                is_team=source in ('TEAM_STATS','GAME_STATE')
                rows=[dict(name=f'Example {i}',**({'team_id':1} if is_team else {'player_id':i}),
                           **{field:(12345 if field in ('transfers_in','net_transfers') else 12.34) for field,_,_ in fields}) for i in range(1,17)]
                data={'rows':rows,'weeks':[16,17,18,19,20,21],'settled_gameweeks':[14]}
                image=renderer.render('team_stats',{'type':'report','source':source,'data':data},1.)
                self.assertEqual(image.size,(3840,2160))
                self.assertEqual(len(ranked_rows(data)),16)
                # A non-background official crest or player portrait appears on each half.
                for x in (160,1960):
                    area=image.crop((x+100,650,x+265,795))
                    colors=area.getcolors(maxcolors=1000000)
                    self.assertTrue(any(rgb in ((224,0,255),(0,223,255)) for _,rgb in colors))
