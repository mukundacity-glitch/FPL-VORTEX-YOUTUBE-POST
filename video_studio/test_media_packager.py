import tempfile
import unittest
from pathlib import Path
from video_studio.media_packager import (popup_starts, assemble, run, probe, stream,
                                         asset_paths, PALETTE, FDR_PALETTE)


class MediaTests(unittest.TestCase):
    def test_absolute_clock(self):
        self.assertEqual(popup_starts(5,360,3), [115,235,355])
        self.assertEqual(popup_starts(120,241,1), [0,120,240])
        self.assertEqual(popup_starts(5,114,3), [])

    def test_no_partial_popup(self):
        self.assertEqual(popup_starts(5,116,3), [])
        self.assertEqual(popup_starts(5,118,3), [115])
        with self.assertRaises(ValueError): popup_starts(0,100,120)

    def test_missing_assets(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError, 'opening.mp4'):
                asset_paths(root)

    def test_palette(self):
        self.assertEqual(PALETTE['navy'], '#070D1F')
        self.assertEqual(FDR_PALETTE['red'], '#da265c')

    def test_real_ffmpeg_assembly_synthetic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def video(name, color, seconds, hz):
                run('ffmpeg','-v','error','-f','lavfi','-i',f'color=c={color}:s=160x90:r=10',
                    '-f','lavfi','-i',f'sine=frequency={hz}:sample_rate=48000', '-t',str(seconds),
                    '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',str(root/name))
            video('opening.mp4','blue',1,440)
            video('popup.mp4','yellow',.5,550)
            video('scene1.mp4','red',2,660)
            video('scene2.mp4','green',2,770)
            for name in ('Background_music.mp3','outro.mp3'):
                run('ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=220:sample_rate=48000','-t','1','-c:a','libmp3lame',str(root/name))
            run('ffmpeg','-v','error','-f','lavfi','-i','color=c=white:s=80x40','-frames:v','1','-threads','1',str(root/'1.png'))
            output=root/'result.mp4'
            report=assemble(root,[root/'scene1.mp4',root/'scene2.mp4'],output,w=160,h=90,fps=10,interval=2)
            self.assertEqual(report['popup_starts_seconds'],[2,4])
            self.assertAlmostEqual(report['duration_seconds'],11.5,delta=.4)
            self.assertEqual(stream(probe(output),'video')['width'],160)
            self.assertTrue(stream(probe(output),'audio'))
            for when in (2.2, 4.2):
                raw = __import__('subprocess').check_output(['ffmpeg','-v','error','-ss',str(when),'-i',str(output),
                    '-frames:v','1','-vf','crop=2:2:80:76,format=rgb24','-f','rawvideo','-'])
                self.assertGreater(raw[0], 180)
                self.assertGreater(raw[1], 180)
                self.assertLess(raw[2], 100)
            with self.assertRaises(ValueError): assemble(root,[root/'scene1.mp4'],output,w=160,h=90,fps=10)
