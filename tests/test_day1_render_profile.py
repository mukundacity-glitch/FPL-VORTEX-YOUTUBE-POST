import os
import unittest
from unittest.mock import patch
from vortex.day1_render_profile import profile, probe, revision_key

class RenderProfileTests(unittest.TestCase):
    def test_exact_profiles(self):
        self.assertEqual((profile("draft").size,profile("draft").fps),((854,480),10))
        self.assertEqual((profile("final").size,profile("final").fps),((3840,2160),30))

    def test_env_and_invalid_profile(self):
        with patch.dict(os.environ,{"VORTEX_DAY1_RENDER_PROFILE":"draft"}):
            self.assertEqual(profile().name,"draft")
        with self.assertRaises(ValueError):
            profile("preview")

    def test_reject_mismatched_resolution_and_fps(self):
        for w,h,f in [(3840,2160,24),(3840,2160,29.97),(854,480,10),(3840,2160,float("nan"))]:
            with self.assertRaises(RuntimeError):
                profile("final").verify(w,h,f)

    def test_probe_exact_metadata(self):
        raw='{"streams":[{"width":854,"height":480,"avg_frame_rate":"10/1","r_frame_rate":"10/1","codec_name":"h264","pix_fmt":"yuv420p"}]}'
        with patch("vortex.day1_render_profile.subprocess.check_output",return_value=raw):
            self.assertEqual(probe("sample.mp4",profile("draft"))["width"],854)
            with self.assertRaises(RuntimeError):
                probe("sample.mp4",profile("final"))

    def test_dedup_profiles_are_independent(self):
        sha="a"*40
        self.assertEqual(revision_key(sha),sha)
        self.assertEqual(revision_key(sha,draft=True),sha+"-draft480p10")
        self.assertEqual(revision_key(sha,provisional=True),sha+"-provisional")
        self.assertEqual(revision_key(sha,draft=True,provisional=True),sha+"-provisional-draft480p10")
