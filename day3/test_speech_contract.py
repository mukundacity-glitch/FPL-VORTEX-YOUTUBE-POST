from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from day3.runtime_status import RuntimeStatus, public_summary
from day3.speech_contract import SharedSpeechError, optional_spoken_note, speech_reason


class SpeechContractTests(unittest.TestCase):
    def test_optional_raw_provider_phrase_cannot_break_required_speech(self):
        def strict(text, **kwargs):
            if "FC" in text:
                raise RuntimeError("FULL-WORD NARRATION blocked: capital abbreviations: FC")
            return text.replace("FPL", "Fantasy Premier League")
        self.assertEqual(optional_spoken_note("Has joined FC Barcelona permanently.", strict, context="note"), "")
        self.assertEqual(optional_spoken_note("FPL reports a hamstring injury.", strict, context="note"),
                         "Fantasy Premier League reports a hamstring injury.")
        self.assertEqual(optional_spoken_note("A source note.", lambda s, **kw: s + "!", context="note"), "")

    def test_checkpoint_names_the_scene_and_rule_but_never_the_text(self):
        cause = RuntimeError("FULL-WORD NARRATION: capital abbreviations: PRIVATE")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            state = RuntimeStatus(path)
            state.checkpoint("notebook_cell", 32)
            try:
                raise RuntimeError("raw anything") from SharedSpeechError([("03_defcon", speech_reason(cause))])
            except RuntimeError as error:
                state.fail(error)
            summary = public_summary(path)
            self.assertIn("defensive contributions: unspoken abbreviations", summary)
            self.assertNotIn("PRIVATE", path.read_text())
            self.assertNotIn("raw anything", path.read_text())

    def test_status_rejects_arbitrary_scene_or_rule(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            path.write_text('{"phase":"notebook_cell","cell":32,"kind":"narration_text","speech":[["private","raw"]]}' )
            self.assertIn("No valid safe", public_summary(path))
