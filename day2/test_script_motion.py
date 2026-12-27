"""Reminder timing, safe lanes, and real transparent/audio media regression."""
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from day2.script_motion import (ASSETS, CTA_BOX, SOCIAL_BOX, logo_frame, popup_clip,
    popup_frame, logo_ident)
from day2.script_packager import reminders, decorate, assemble_script
from video_studio.media_packager import duration, probe, run, stream

ROOT=Path(__file__).resolve().parents[1]
FONT=ROOT/'day3/assets/fonts/BarlowCondensed-Bold.ttf'


class TimingTests(unittest.TestCase):
    def test_four_social_sections_and_absolute_150_second_cta_clock(self):
        events=reminders(3.2,[115.]*9,2.)
        social=[e for e in events if e['kind']=='social']
        ctas=[e for e in events if e['kind']=='cta']
        self.assertEqual(len(social),4)
        self.assertEqual(len({int(e['start']//117) for e in social}),4)
        self.assertEqual([round(e['start']+3.2,1) for e in ctas],[150.,300.,450.,600.,750.,900.])
        for i,e in enumerate(events):
            for other in events[i+1:]:
                self.assertTrue(e['start']+e['seconds']<=other['start'] or other['start']+other['seconds']<=e['start'])

    def test_no_partial_end_or_transition_overlap_and_bad_inputs_rejected(self):
        events=reminders(3.2,[145.,80.,70.,10.],2.)
        spans=[(0.,145.),(147.,227.),(229.,299.),(301.,311.)]
        for e in events:
            self.assertTrue(any(a<=e['start'] and e['start']+e['seconds']<=b for a,b in spans))
        for durations in ([],[0.],[float('nan')]):
            with self.assertRaises(ValueError):reminders(3.2,durations,2.)
        self.assertEqual(reminders(3.2,[2.],2.),[])

    def test_short_chapter_cards_still_allow_four_complete_social_appearances(self):
        events=reminders(3.2,[4.,2.,180.,2.,180.,2.,180.,4.,4.],2.)
        social=[e for e in events if e['kind']=='social']
        self.assertEqual(len(social),4)
        for i,e in enumerate(events):
            for other in events[i+1:]:
                self.assertTrue(e['start']+e['seconds']<=other['start'] or other['start']+other['seconds']<=e['start'])

    def test_click_transient_matches_mouse_visual(self):
        import wave
        from array import array
        from day2.script_motion import CTA_CLICK_SECONDS,CUE_CLICK_SECONDS
        with wave.open(str(ASSETS/'popup_cue.wav'),'rb') as source:
            samples=array('h',source.readframes(source.getnframes()))
            measured=max(range(len(samples)),key=lambda i:abs(samples[i]))/source.getnchannels()/source.getframerate()
        self.assertAlmostEqual(measured,CUE_CLICK_SECONDS,delta=.001)
        self.assertAlmostEqual((CTA_CLICK_SECONDS-CUE_CLICK_SECONDS)+measured,2.1,delta=.001)

    def test_reserved_boxes_clear_panels_captions_and_each_other(self):
        self.assertGreater(CTA_BOX[1],926)
        self.assertGreater(SOCIAL_BOX[1],CTA_BOX[3])
        for box in (CTA_BOX,SOCIAL_BOX):
            self.assertLessEqual(box[2],1920);self.assertLessEqual(box[3],1080)


class MotionTests(unittest.TestCase):
    def test_logo_moves_and_popup_alpha_disappears_without_a_black_rectangle(self):
        logo=Image.new('RGBA',(400,150),'#f4ce81')
        a=logo_frame(logo,(640,360),.1,2.)
        b=logo_frame(logo,(640,360),1.,2.)
        self.assertIsNotNone(ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox())
        for kind,seconds,size in (('cta',5.,(430,42)),('social',6.,(1100,96))):
            for t in (0.,seconds):
                self.assertIsNone(popup_frame(kind,ROOT,FONT,size,t).getchannel('A').getbbox())
            self.assertIsNotNone(popup_frame(kind,ROOT,FONT,size,2.5).getchannel('A').getbbox())

    def test_real_ffmpeg_idents_and_both_popup_types_have_audio_and_preserve_length(self):
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp)
            ident=logo_ident(ROOT,work,'bridge',320,180,10)
            self.assertAlmostEqual(duration(probe(ident)),2.,delta=.1)
            self.assertIsNotNone(stream(probe(ident),'audio'))
            # A short spoken-audio stand-in checks welcome padding and audio mixing.
            welcome=work/'voice.wav'
            run('ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=700:sample_rate=48000','-t','2.7',str(welcome))
            intro=logo_ident(ROOT,work,'welcome',320,180,10,narration=welcome)
            self.assertGreaterEqual(duration(probe(intro)),3.4)
            clip=popup_clip('cta',ROOT,FONT,work,320,180,10)
            self.assertIn(stream(probe(clip),'video')['pix_fmt'],('argb','rgba'))
            body=work/'body.mp4'
            run('ffmpeg','-v','error','-f','lavfi','-i','color=c=navy:s=320x180:r=10',
                '-f','lavfi','-i','sine=frequency=700:sample_rate=48000','-t','13',
                '-c:v','libx264','-threads','1','-c:a','aac',str(body))
            result=work/'decorated.mp4'
            events=[dict(kind='cta',start=1.,seconds=5.),dict(kind='social',start=7.,seconds=6.)]
            decorate(body,result,ROOT,FONT,work,320,180,10,events)
            self.assertAlmostEqual(duration(probe(result)),duration(probe(body)),delta=.1)
            run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(result),'-f','null','-')
            # Full script assembly works without old opening.mp4 or popup.mp4 assets.
            assets=work/'root';assets.mkdir()
            for name in ('1.png','Background_music.mp3','outro.mp3','3.png'):
                (assets/name).symlink_to(ROOT/name)
            final=work/'final.mp4'
            report=assemble_script(assets,[body,body],final,opening=intro,transition=ident,font=FONT,w=320,h=180,fps=10)
            self.assertAlmostEqual(report['duration_seconds'],duration(probe(intro))+34.,delta=.2)
            self.assertEqual(len([e for e in report['reminders'] if e['kind']=='social']),2)


if __name__=='__main__':unittest.main()
