"""Real programme clocks, chapter windows, transparent reminders and final media."""
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageChops
from day2.script_motion import (ASSETS, CTA_BOX, SOCIAL_BOX, TRANSITION_SECONDS, SOUND_CUES,
    logo_frame, transition_frame, thank_you_frame, popup_clip, popup_frame, logo_ident)
from day2.script_packager import reminders, chapter_timeline, decorate, assemble_script
from day2.script_video import CHAPTERS
from video_studio.media_packager import duration, probe, run, stream

ROOT=Path(__file__).resolve().parents[1]
FONT=ROOT/'day3/assets/fonts/BarlowCondensed-Bold.ttf'


class TimingTests(unittest.TestCase):
    def test_real_clocks_have_no_early_footer_and_independent_reminders(self):
        events=reminders(3.2,[920.],TRANSITION_SECONDS)
        absolute=lambda kind:[round(e['start']+3.2,2) for e in events if e['kind']==kind]
        self.assertEqual(absolute('social'),[120.,240.,360.,480.,600.,720.,840.])
        self.assertEqual(absolute('engagement'),[150.,300.,450.,600.,750.,900.])
        self.assertEqual(absolute('subscribe'),[240.,480.,720.])
        self.assertEqual(reminders(3.2,[70.],TRANSITION_SECONDS),[])

    def test_title_player_subsections_have_only_four_major_chapter_transitions(self):
        chapters=[CHAPTERS[i] for i in range(1,10)]
        spans,bridges,body=chapter_timeline([10.]*9,1.2,chapters)
        self.assertEqual(len(spans),5)
        self.assertEqual(len(bridges),4)
        self.assertEqual([round(t,1) for t in bridges],[10.,31.2,52.4,73.6])
        self.assertAlmostEqual(body,94.8)
        # No metadata means a continuous body, never a flash between every clip.
        self.assertEqual(chapter_timeline([10.]*3,1.2)[1],[])

    def test_reminders_move_past_logo_windows_without_firing_early(self):
        events=reminders(3.2,[116.8,300.],1.2,['buy','sell'])
        social=next(e for e in events if e['kind']=='social')
        self.assertAlmostEqual(social['start']+3.2,121.2)
        for e in events:
            self.assertFalse(e['start']<118. and e['start']+e['seconds']>116.8)
        for durations in ([],[0.],[float('nan')]):
            with self.assertRaises(ValueError):reminders(3.2,durations,1.2)
        with self.assertRaises(ValueError):chapter_timeline([30.],1.2,['buy','sell'])

    def test_150_and_240_second_collision_keeps_subscribe_and_delays_icons(self):
        events=reminders(3.2,[1450.],1.2)
        subscribe=next(e for e in events if e['kind']=='subscribe' and abs(e['start']+3.2-1200)<.01)
        icons=next(e for e in events if e['kind']=='engagement' and 1200<=e['start']+3.2<1210)
        self.assertAlmostEqual(icons['start'],subscribe['start']+5.35)
        above=[e for e in events if e['kind']!='social']
        for i,e in enumerate(above):
            for other in above[i+1:]:
                self.assertTrue(e['start']+e['seconds']<=other['start'] or other['start']+other['seconds']<=e['start'])

    def test_sound_peaks_align_with_thumb_bell_and_mouse_actions(self):
        import wave
        from array import array
        for cues in SOUND_CUES.values():
            for filename,action,peak,gain in cues:
                with wave.open(str(ASSETS/filename),'rb') as source:
                    samples=array('h',source.readframes(source.getnframes()))
                    measured=max(range(len(samples)),key=lambda i:abs(samples[i]))/source.getnchannels()/source.getframerate()
                self.assertAlmostEqual(measured,peak,delta=.001)
                self.assertAlmostEqual((action-peak)+measured,action,delta=.001)
                self.assertGreaterEqual(action-peak,0)

    def test_reserved_boxes_clear_player_panels_and_each_other(self):
        self.assertGreater(CTA_BOX[1],926)
        self.assertGreater(SOCIAL_BOX[1],926)
        self.assertLess(SOCIAL_BOX[2],CTA_BOX[0])
        self.assertGreaterEqual(CTA_BOX[3]-CTA_BOX[1],130)
        for box in (CTA_BOX,SOCIAL_BOX):
            self.assertLessEqual(box[2],1920);self.assertLessEqual(box[3],1080)


class MotionTests(unittest.TestCase):
    def test_logo_sweeps_right_to_left_and_all_popup_kinds_disappear(self):
        logo=Image.new('RGBA',(400,150),'#f419d1')
        positions=[]
        for t in (.1,.4,.8,1.):
            im=transition_frame(logo,(640,360),t,1.2).convert('RGB')
            mask=Image.new('RGB',im.size,'#f419d1')
            pixels=im.load();xs=[x for x in range(im.width) if any(pixels[x,y]==(244,25,209) for y in range(im.height))]
            positions.append(sum(xs)/len(xs))
        self.assertTrue(all(a>=b for a,b in zip(positions,positions[1:])))
        for kind,seconds,size in (('subscribe',5.,(934,140)),('engagement',5.,(934,140)),('social',6.,(894,98))):
            for t in (0.,seconds):
                self.assertIsNone(popup_frame(kind,ROOT,FONT,size,t).getchannel('A').getbbox())
            self.assertIsNotNone(popup_frame(kind,ROOT,FONT,size,2.5).getchannel('A').getbbox())
        # Both requested icon colours exist on a clearly visible white strip.
        icon=popup_frame('engagement',ROOT,FONT,(900,134),2.5).convert('RGB')
        colours=icon.getcolors(maxcolors=900*134)
        self.assertTrue(any(n>300 and c==(255,255,255) for n,c in colours))
        self.assertTrue(any(n>300 and c==(8,122,241) for n,c in colours))
        self.assertTrue(any(n>300 and c==(216,161,17) for n,c in colours))
        # Full-page text is drawn beneath the logo rather than in the footer lane.
        self.assertIsNotNone(ImageChops.difference(thank_you_frame(logo,FONT,(640,360),1.).convert('RGB'),
                                                thank_you_frame(logo,FONT,(640,360),0.).convert('RGB')).getbbox())

    def test_real_ffmpeg_idents_separate_cues_and_full_assembly(self):
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp)
            ident=logo_ident(ROOT,work,'bridge',320,180,10)
            self.assertAlmostEqual(duration(probe(ident)),1.2,delta=.1)
            self.assertIsNotNone(stream(probe(ident),'audio'))
            welcome=work/'voice.wav'
            run('ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=700:sample_rate=48000','-t','2.7',str(welcome))
            intro=logo_ident(ROOT,work,'welcome',320,180,10,narration=welcome)
            clip=popup_clip('engagement',ROOT,FONT,work,320,180,10)
            self.assertIn(stream(probe(clip),'video')['pix_fmt'],('argb','rgba'))
            body=work/'body.mp4'
            run('ffmpeg','-v','error','-f','lavfi','-i','color=c=navy:s=320x180:r=10',
                '-f','lavfi','-i','sine=frequency=700:sample_rate=48000','-t','19',
                '-c:v','libx264','-threads','1','-c:a','aac',str(body))
            result=work/'decorated.mp4'
            events=[dict(kind='engagement',start=1.,seconds=5.),dict(kind='subscribe',start=7.,seconds=5.),
                    dict(kind='social',start=13.,seconds=6.)]
            decorate(body,result,ROOT,FONT,work,320,180,10,events)
            self.assertAlmostEqual(duration(probe(result)),duration(probe(body)),delta=.1)
            run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(result),'-f','null','-')
            assets=work/'root';assets.mkdir()
            for name in ('1.png','Background_music.mp3','outro.mp3','3.png'):(assets/name).symlink_to(ROOT/name)
            final=work/'final.mp4'
            report=assemble_script(assets,[body,body,body],final,opening=intro,transition=ident,font=FONT,
                                   w=320,h=180,fps=10,chapters=['buy','buy','sell'])
            self.assertAlmostEqual(report['duration_seconds'],duration(probe(intro))+64.2,delta=.3)
            self.assertEqual(len(report['chapter_transitions_seconds']),1)
            self.assertEqual(report['reminders'],[])


if __name__=='__main__':unittest.main()
