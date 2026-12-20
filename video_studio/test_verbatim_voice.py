import tempfile
import unittest
from unittest.mock import patch
from video_studio import episode_video
from video_studio.release_contract import review_identity
from video_studio.voice_runtime import prepare_verbatim_voice_review, VOICE_RENDER_POLICY

class VerbatimVoiceTests(unittest.TestCase):
    def test_diagnostic_never_rewrites_tts_input(self):
        original = "Bruno Fernandes scored 12 points in GW16."
        diagnostic = {"validation_passed": True, "unresolved_count": 0}
        with patch("video_studio.voice_runtime.prepare_voice_review", return_value=("B.Fernandes scored twelve points.", diagnostic)):
            spoken, review = prepare_verbatim_voice_review(original, {}, [], draft=True)
        self.assertEqual(spoken, original)
        self.assertTrue(review["normalizer_would_change_text"])
        self.assertTrue(review["audio_review_required"])
        self.assertNotIn("validation_passed", review)

    def test_real_normalizer_is_diagnostic_only(self):
        original = "FPL VORTEX. GW16."
        roster = {"elements": [], "teams": []}
        for draft in (True, False):
            spoken, review = prepare_verbatim_voice_review(original, roster, [], draft=draft)
            self.assertEqual(spoken, original)
            self.assertTrue(review["normalizer_would_change_text"])
            self.assertTrue(review["audio_review_required"])
        with self.assertRaises(ValueError):
            prepare_verbatim_voice_review("FPL VORTEX. XYZ.", roster, [], draft=False)

    def test_render_routes_original_to_speech(self):
        original = "Bruno Fernandes scored 12 points in GW16."
        seen = []
        class StopBeforeEncoding(Exception):
            pass
        async def fake_speak(text, settings, target):
            seen.append(text)
            raise StopBeforeEncoding()
        episode = {"render_profile": {"name": "draft"}, "sections": {"INTRO": {"script": original, "narration": {}, "directions": {}}}}
        bindings = {"speech_roster": {}}
        diagnostic = {"validation_passed": True, "unresolved_count": 0}
        with tempfile.TemporaryDirectory() as work:
            with patch("video_studio.episode_video.BoardRenderer"), patch("video_studio.episode_video.scene_panels", return_value=[{"section": "INTRO", "panels": []}]), patch("video_studio.voice_runtime.prepare_voice_review", return_value=("rewritten", diagnostic)):
                with self.assertRaises(StopBeforeEncoding):
                    episode_video.render_episode(episode, bindings, work + "/render", {}, work, speak=fake_speak)
        self.assertEqual(seen, [original])

    def test_review_identity_binds_voice_policy(self):
        bindings = {"official_assets": {"players": {}, "crests": {}}, "provenance": {"forecast_sha256": "f"}, "reports": {}, "next6_xpts": {}, "scenes": {}, "blocked_reports": []}
        identity = review_identity({}, bindings)
        self.assertEqual(identity["voice_render_policy"], VOICE_RENDER_POLICY)
        old_identity = dict(identity)
        del old_identity["voice_render_policy"]
        self.assertNotEqual(old_identity, identity)

