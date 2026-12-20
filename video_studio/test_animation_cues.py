"""Run the existing hero-cue checks in the unittest workflow gate."""
import unittest

from video_studio import test_hero_cues

def load_tests(loader, tests, pattern):
  for check in (test_hero_cues.test_intro_animation_adds_hero, test_hero_cues.test_intro_keeps_narration_and_dedupes, test_hero_cues.test_chapter_cue_only_when_hero_card_asked, test_hero_cues.test_ambiguous_skipped, test_hero_cues.test_no_cues_unchanged):
    tests.addTest(unittest.FunctionTestCase(check))
  return tests
