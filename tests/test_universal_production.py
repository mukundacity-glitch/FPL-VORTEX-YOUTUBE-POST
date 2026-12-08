import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from design_system.media_qa import measure
from design_system.voice import voice_config, wc_fh_scene_profile
from wc_fh.universal_runtime import patch_voice_profile

SOURCE = """def vx_narration_profile(segment):
    if vx_narration_scene(segment).get('visual_type') in ('wc_blueprint','fh_blueprint','wc_analysis','fixture_heatmap','wc_squad_plan'):
        return dict(VX_INTRO_TTS_PROFILE)
    return dict(VX_FIXED_TTS_PROFILE)
"""


class ProductionVoiceTests(unittest.TestCase):
    def test_legacy_mode_keeps_source_unchanged(self):
        with patch.dict(os.environ, {"VORTEX_UNIVERSAL_DESIGN": "0"}):
            self.assertEqual(patch_voice_profile(SOURCE), SOURCE)

    def test_pinned_profile_selection(self):
        with patch.dict(os.environ, {"VORTEX_UNIVERSAL_DESIGN": "1"}):
            patched = patch_voice_profile(SOURCE)
            namespace = {"vx_narration_scene": lambda x: x, "VX_TTS_VOICE": "en-GB-RyanNeural"}
            exec(compile(patched, "<test fixture>", "exec"), namespace)
            for visual in ("wc_blueprint", "fh_blueprint", "wc_analysis", "fixture_heatmap", "wc_squad_plan", "wc_captaincy_final"):
                self.assertEqual(namespace["vx_narration_profile"]({"visual_type": visual}), wc_fh_scene_profile(visual)[1])
            self.assertNotIn("fh_blueprint", voice_config()["selection"]["preserve_raw_pause_visual_types"])

    def test_unknown_source_fails_closed(self):
        with patch.dict(os.environ, {"VORTEX_UNIVERSAL_DESIGN": "1"}):
            with self.assertRaises(ValueError):
                patch_voice_profile("def vx_narration_profile(segment):\n    return {}\n")


class MediaTests(unittest.TestCase):
    def test_preview_rejected_as_final(self):
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory) / "test-only.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=24:d=3",
                            "-f", "lavfi", "-i", "sine=f=440:sample_rate=48000:duration=3",
                            "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-ac", "2", "-shortest", str(media)], check=True)
            self.assertTrue(measure(media, final=False)["decode_ok"])
            with self.assertRaisesRegex(ValueError, "4K24"):
                measure(media)

    def test_missing_media_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "missing"):
                measure(Path(directory) / "missing.mp4")


if __name__ == "__main__":
    unittest.main()
