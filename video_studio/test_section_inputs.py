import re
import unittest
from pathlib import Path

from video_studio.master_script import parse_master_script, require_locked_sections
from video_studio.render_contract import parse_section
from video_studio.section_inputs import SECTIONS, all_input_names, assemble_master_script, input_names

WORKFLOW = Path(__file__).resolve().parents[1] / '.github' / 'workflows' / 'manual-studio.yml'


class SectionInputTests(unittest.TestCase):
    def test_workflow_declares_exactly_the_section_inputs_within_github_limit(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        block = text[text.index('    inputs:\n'):text.index('  pull_request:')]
        declared = re.findall(r'^      ([a-z0-9_]+):\n', block, re.M)
        self.assertEqual(declared, ['render_profile'] + all_input_names())
        self.assertLessEqual(len(declared), 25)

    def test_all_blank_boxes_fall_back_to_saved_script(self):
        self.assertEqual(assemble_master_script({}), '')
        self.assertEqual(assemble_master_script({'s01_intro_narration': '   '}), '')

    def test_boxes_assemble_into_locked_script_with_speech_only_from_narration(self):
        inputs = {}
        for i, (key, title) in enumerate(SECTIONS, 1):
            n, a = input_names(i, key)
            inputs[n] = f'Spoken words for {key.replace("_", " ")}.'
            inputs[a] = 'Reveal the board. Show the Gabriel hero card.'
        sections = require_locked_sections(parse_master_script(assemble_master_script(inputs)))
        self.assertEqual(list(sections), [k for k, _t in SECTIONS])
        for key, text in sections.items():
            parsed = parse_section(text)
            self.assertEqual(parsed['script'], f'Spoken words for {key.replace("_", " ")}.')
            self.assertIn('hero card', parsed['directions']['animation'])

    def test_pasted_multiline_text_is_flattened_not_lost(self):
        inputs = {'s01_intro_narration': 'Line one.\nLine two.', 's01_intro_animation': 'Fade in.\n\nZoom.'}
        out = assemble_master_script(inputs)
        self.assertIn('Narration:\nLine one. Line two.', out)
        self.assertIn('Animation:\nFade in. Zoom.', out)


if __name__ == '__main__':
    unittest.main()
