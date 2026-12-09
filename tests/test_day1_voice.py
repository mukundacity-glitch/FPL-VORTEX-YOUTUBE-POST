import ast
import asyncio
import base64
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import AsyncMock, patch

from vortex.day1_notebook_runtime import patch_day1_voice, patch_market_opening
from vortex.day1_shared_inputs import VOICE_REF, materialize_source
from vortex.day1_voice import ENV, PROFILE, read_profile, settings

TEST_PROFILE = {
    "voice": "en-GB-RyanNeural",
    # Deliberately non-production settings prove consumers read the source.
    "profiles": {"default": {"rate": "+9%", "pitch": "-1Hz", "volume": "+2%"},
                 "animated": {"rate": "+14%", "pitch": "+3Hz", "volume": "+1%"}},
    "animated_visual_types": ["wc_blueprint"],
}
RAW = json.dumps(TEST_PROFILE).encode()
EXPECTED = {"voice": TEST_PROFILE["voice"], **TEST_PROFILE["profiles"]["default"]}


class Day1VoiceTests(TestCase):
    def test_admission_is_independent_of_market_packet(self):
        def fetch(path):
            self.assertEqual(path, f"/contents/{PROFILE}?ref={VOICE_REF}")
            return {"type": "file", "path": PROFILE, "size": len(RAW), "encoding": "base64",
                    "content": base64.b64encode(RAW).decode()}
        with TemporaryDirectory() as tmp, patch.dict(
            "vortex.day1_voice.INPUTS", {PROFILE: hashlib.sha256(RAW).hexdigest()}
        ):
            file = Path(tmp) / PROFILE
            materialize_source(Path(tmp), None, request=fetch, voice_only=True)
            with patch.dict("os.environ", {ENV: str(file), "VORTEX_DAY1_SHARED_PACKET": "missing"}):
                self.assertEqual(settings(), EXPECTED)
                self.assertEqual(settings(visual_type="wc_blueprint")["rate"], "+14%")
                file.write_bytes(RAW + b" ")
                with self.assertRaisesRegex(ValueError, "digest"):
                    settings()
        with patch.dict("os.environ", {ENV: ""}):
            with self.assertRaisesRegex(RuntimeError, "no local preset"):
                settings()

    def test_three_notebook_chapters_share_profile_and_keep_word_timing(self):
        raw = (Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text()
        source = patch_day1_voice(patch_market_opening(raw))
        compile(source, "Day 1", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        self.assertNotIn('VOICE = "en-GB-RyanNeural"', source)
        self.assertNotIn("review_voice_profile(mood, variation=", source)
        self.assertNotIn('profile["rate"] = "+0%"', source)
        self.assertNotIn("rate_override", source)
        self.assertIn('kwargs["boundary"] = "WordBoundary"', source)
        a = source.index("from vortex.day1_voice import settings as _vx_day1_voice_settings")
        b = source.index('print(f"✅ TTS voice: {VOICE}")', a)
        namespace = {}
        with patch("vortex.day1_voice.settings", return_value=EXPECTED):
            exec(source[a:b], namespace)
        self.assertEqual(namespace["VOICE"], EXPECTED["voice"])
        for mood in ("intro", "key_stat", "analysis", "warning"):
            self.assertEqual(namespace["vx_tts_profile"](mood), TEST_PROFILE["profiles"]["default"])

    def test_boundary_renderer_uses_shared_voice_parameters(self):
        from vortex.day1_engine import boundary
        with TemporaryDirectory() as folder, patch("vortex.day1_voice.settings", return_value=EXPECTED), \
                patch("edge_tts.Communicate") as communicate, patch.object(boundary, "voice_duration"):
            communicate.return_value.save = AsyncMock()
            asyncio.run(boundary.make_voices([{"narration": "Check the deadline."}], Path(folder)))
            communicate.assert_called_once_with("Check the deadline.", **EXPECTED)
