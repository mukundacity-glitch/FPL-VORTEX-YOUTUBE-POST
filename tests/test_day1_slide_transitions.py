import array
from fractions import Fraction
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vortex.day1_final_scenes import SCENE_KEYS
from vortex.day1_media import (
    SLIDE_TRANSITION_LOGO, _filter_graph, _optional_transition_music_excerpt,
    _slide_transitions, _transition_music_excerpt,
)


class SlideTransitionTests(unittest.TestCase):
    def test_four_windows_end_at_existing_chapter_frames(self):
        durations = (12.3, 32.8, 15.0, 44.2, 21.1)
        qa = {
            "scene_keys": list(SCENE_KEYS),
            "sections": [
                {"key": key, "duration": seconds}
                for key, seconds in zip(SCENE_KEYS, durations, strict=True)
            ],
        }
        cuts = _slide_transitions(qa, sum(durations), Fraction(30))
        self.assertEqual(tuple(key for key, _, _ in cuts), SCENE_KEYS[1:])
        for i, (_, first, past) in enumerate(cuts, 1):
            self.assertEqual(past, round(sum(durations[:i]) * 30))
            self.assertEqual(past - first, 9)
        with self.assertRaisesRegex(RuntimeError, "five scenes in order"):
            _slide_transitions({**qa, "sections": qa["sections"][1:]}, sum(durations), Fraction(30))

    def test_bad_music_excerpt_keeps_the_approved_bed_and_logo(self):
        with patch("vortex.day1_media._transition_music_excerpt", side_effect=RuntimeError("silent")), patch("builtins.print") as warning:
            cue = _optional_transition_music_excerpt(Path("background.mp3"), .3)
        self.assertIsNone(cue)
        warning.assert_called_once()
        with_logo = _filter_graph(width=320, height=180, fps=Fraction(30),
                                  opening_duration=0, program_duration=40, include_opening=False,
                                  transitions=(("chapter_two", 351, 360),), transition_cue=cue)
        self.assertIn("[2:a]", with_logo)
        self.assertIn("amix=inputs=3", with_logo)
        self.assertIn("[4:v]", with_logo)

    @unittest.skipUnless(which("ffmpeg"), "ffmpeg is required for media smoke proof")
    def test_real_logo_and_music_cover_only_existing_join_windows(self):
        def ffmpeg(*args):
            return subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
                check=True, capture_output=True,
            ).stdout

        def frame(path, n):
            return ffmpeg("-i", path, "-vf", f"select=eq(n\\,{n})", "-frames:v", "1",
                          "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "rawvideo", "-")

        with TemporaryDirectory() as temporary:
            base = Path(temporary) / "voice.mkv"
            # A known narration pause straddles the cut, as with Edge TTS between scenes.
            ffmpeg("-f", "lavfi", "-i", "color=c=navy:d=15:r=30:s=320x180",
                   "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=15",
                   "-af", "volume=0:enable='between(t,3.6,4.1)+between(t,6.6,7.1)'",
                   "-c:v", "ffv1", "-c:a", "pcm_s16le", base)
            background = Path(temporary) / "Background_music.wav"
            # Simulate a cinematic stem with pauses at both joins but a verified
            # audible excerpt earlier in the same file.
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=170:sample_rate=48000:duration=15",
                   "-af", "volume=0:enable='between(t,3.5,4.3)+between(t,6.5,7.3)'",
                   "-c:a", "pcm_s16le", background)
            cue = _transition_music_excerpt(background, .30)
            self.assertLess(cue[0], 15)
            videos = []
            boundaries = (("chapter_two", 111, 120), ("chapter_three", 201, 210))
            for label, cuts in (("reference", ()), ("with-logo", boundaries)):
                target = Path(temporary) / f"{label}.mkv"
                graph = _filter_graph(width=320, height=180, fps=Fraction(30),
                                      opening_duration=0.0, program_duration=15,
                                      include_opening=False, transitions=cuts,
                                      transition_cue=cue if cuts else None)
                args = ["-i", base, "-i", base,
                        "-i", background,
                        "-f", "lavfi", "-i", "sine=frequency=120:sample_rate=48000:duration=15"]
                if cuts:
                    args.extend(("-i", SLIDE_TRANSITION_LOGO))
                ffmpeg(*args, "-filter_complex_threads", "1", "-filter_complex", graph,
                       "-map", "[final_video]", "-map", "[final_audio]",
                       "-c:v", "ffv1", "-c:a", "pcm_s16le", "-shortest", target)
                videos.append(target)
            before, after = videos
            for index in (110, 120, 200, 210, 449):
                self.assertEqual(frame(before, index), frame(after, index), index)
            for index in (115, 205):
                self.assertTrue(frame(after, index))
                self.assertNotEqual(frame(before, index), frame(after, index))
            audio = [
                ffmpeg("-i", target, "-map", "0:a:0", "-f", "s16le", "-")
                for target in videos
            ]
            old, new = (array.array("h", payload) for payload in audio)
            self.assertEqual(len(old), len(new), "no audio duration was inserted or removed")
            for instant in (1.0, 5.0, 8.0):
                sample = round(instant * 48000 * 2)
                self.assertEqual(old[sample:sample+1920], new[sample:sample+1920])
            for instant in (3.8, 6.8):
                sample = round(instant * 48000 * 2)
                self.assertLess(max(map(abs, old[sample:sample+1920])), 30)
                self.assertGreater(max(map(abs, new[sample:sample+1920])), 150)



if __name__ == "__main__":
    unittest.main()
