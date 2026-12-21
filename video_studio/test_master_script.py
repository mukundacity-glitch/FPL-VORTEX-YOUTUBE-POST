import unittest
from video_studio.master_script import parse_master_script, TITLES, require_locked_sections
from video_studio.render_contract import parse_section


class MasterScriptTests(unittest.TestCase):
    def test_all_twelve_headings(self):
        text = '# VORTEX Studio – Master Script\n' + '\n'.join(
            f'## {i}. {title}\nNarration: Exact words {i}.' for i, title in enumerate(TITLES, 1))
        self.assertEqual(list(parse_master_script(text)), list(TITLES.values()))

    def test_narration_and_directions_are_separate(self):
        result = parse_master_script('## INTRO & HOOK\nTimestamp: 00:00–00:10\n'
            'Narration: Hello managers!\nAnimation: Reveal player card.\nGraphics: FDR tiles.\n'
            'Voice settings: rate: +7%\nNarration: Let us begin.')
        p = parse_section(result['intro'])
        self.assertEqual(p['script'], 'Hello managers!\nLet us begin.')
        self.assertEqual(p['directions']['timing'], '00:00–00:10')
        self.assertEqual(p['directions']['animation'], 'Reveal player card.')
        self.assertEqual(p['directions']['graphics'], 'FDR tiles.')
        self.assertEqual(p['narration']['rate'], '+7%')

    def test_plain_and_bracket_headings(self):
        self.assertEqual(parse_master_script('[FINAL THOUGHTS]\nGood luck!'), {'final': 'Good luck!'})
        self.assertEqual(parse_master_script('## Top xPts - Next 6 Gameweeks\nWords.'), {'next6_xpts': 'Words.'})

    def test_empty_and_invalid_fail(self):
        for value in ('', 'INTRO & HOOK\nAnimation: move'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_master_script(value)

    def test_blank_unused_headings_are_ignored(self):
        self.assertEqual(parse_master_script('INTRO & HOOK\n\nFINAL THOUGHTS\nBye.'), {'final': 'Bye.'})

    def test_large_section(self):
        text = 'x' * 20000
        self.assertEqual(parse_master_script('INTRO & HOOK\n' + text)['intro'], text)

    def test_flattened_paste(self):
        text = '1. INTRO & HOOK Narration: Welcome. Animation: Fade in. 4. TEAM STATISTICS Narration: Team analysis. Graphics: Team chart.'
        result = parse_master_script(text)
        self.assertEqual(list(result), ['intro', 'team_stats'])
        self.assertEqual(parse_section(result['intro'])['script'], 'Welcome.')
        self.assertEqual(parse_section(result['intro'])['directions']['animation'], 'Fade in.')
        self.assertEqual(parse_section(result['team_stats'])['script'], 'Team analysis.')
        self.assertEqual(parse_section(result['team_stats'])['directions']['graphics'], 'Team chart.')

    def test_timed_markdown_and_aliases(self):
        result = parse_master_script('FPL GW17 video\n---\n### 00:00–00:10 Intro\n**Voiceover:** Hello!\n**Visuals:** Player card\n## Slide 1 — Team Stats (00:10–00:30)\nNarration: Team data.')
        self.assertEqual(list(result), ['intro', 'team_stats'])
        self.assertEqual(parse_section(result['intro'])['script'], 'Hello!')
        self.assertEqual(parse_section(result['intro'])['directions']['timing'], '00:00–00:10')
        self.assertEqual(parse_section(result['team_stats'])['directions']['timing'], '00:10–00:30')

    def test_plain_narration_and_repeat_sections(self):
        self.assertEqual(parse_master_script('A plain paragraph.'), {'intro': 'A plain paragraph.'})
        self.assertEqual(parse_master_script('INTRO\nFirst.\nINTRO\nSecond.'), {'intro': 'First.\nSecond.'})

    def test_unknown_bracket_cue_not_spoken(self):
        p = parse_section(parse_master_script('INTRO\nNarration: Hello.\n[Cut to table]\nUse model data.\nNarration: Next.')['intro'])
        self.assertEqual(p['script'], 'Hello.\nNext.')
        self.assertIn('Cut to table', p['directions']['graphics'])

    def test_markdown_standalone_labels_and_production_cues(self):
        text = """## 1. INTRO & HOOK 25 second
**Timestamp:** 00:00–00:25
**NARRATION**
Is it time to sell **Isak**?
**00:03 · Player card exits**
Reveal a player image and animate the numbers.
### Animation Style
Show six fixtures.
**Narration:**
Buy **Calvert-Lewin** &amp; climb the ranks.
**Graphics Layout**
Two columns, 8 left and 8 right."""
        result = parse_section(parse_master_script(text)['intro'])
        self.assertEqual(result['script'], 'Is it time to sell Isak?\nBuy Calvert-Lewin & climb the ranks.')
        self.assertIn('Reveal a player image', result['directions']['animation'])
        self.assertIn('Two columns', result['directions']['graphics'])
        self.assertNotIn('*', result['script'])

    def test_all_locked_sections_required_before_workflow(self):
        full = '\n'.join(f'## {i}. {title}\n**NARRATION**\nWords {i}.' for i,title in enumerate(TITLES,1))
        self.assertEqual(list(require_locked_sections(parse_master_script(full))),list(TITLES.values()))
        with self.assertRaisesRegex(ValueError,'all 12'):
            require_locked_sections(parse_master_script('INTRO\nNarration: Hello.'))
        with self.assertRaisesRegex(ValueError,'check order'):
            require_locked_sections(dict(reversed(list(parse_master_script(full).items()))))

    def test_preamble_and_qualified_narration_never_spoken(self):
        s="""# Premium production settings
**Graphics:** Full board.
**Narration settings:** Ryan
## 1. INTRO & HOOK — Timestamp: 00:00–00:25
### 🎙️ **Narration (Ryan)**
Welcome **managers**.
### **Animation**
Fade to a pitch."""
        out=parse_section(parse_master_script(s)['intro'])
        self.assertEqual(out['script'],'Welcome managers.')
        self.assertEqual(out['directions']['timing'],'00:00–00:25')
        self.assertEqual(out['directions']['animation'],'Fade to a pitch.')
        mixed=parse_master_script('INTRO\nWords mixed with instructions.\nAnimation: Fade.')['intro']
        self.assertEqual(parse_section(mixed)['script'],'Words mixed with instructions.')
        self.assertEqual(parse_section(mixed)['directions']['animation'],'Fade.')


class InlineCueStrippingTests(unittest.TestCase):
    def test_inline_cues_are_never_spoken(self):
        from video_studio.master_script import spoken_plain
        raw = ('[Camera pushes in] Welcome back! (pause 2s) *Cut to chart* Salah (GW17, £12.5m) leads '
               'with 3.2 xPts. [SFX: whoosh] #FF00AA {zoom in} (Animation: lion head reveal) Haaland *really* delivers.')
        self.assertEqual(spoken_plain(raw),
                         'Welcome back! Salah (GW17, £12.5m) leads with 3.2 xPts. Haaland really delivers.')

    def test_labelled_script_block_strips_inline_cues(self):
        from video_studio.master_script import parse_master_script
        out = parse_master_script('## INTRO & HOOK\n**Animation:** Fade in\n**Script:** [Cut to logo] Hello Vortex. (beat) Let us go.\n')
        self.assertIn('Hello Vortex. Let us go.', out['intro'])
        self.assertNotIn('Cut to logo', out['intro'].split('[ANIMATION]')[-1].split('[SCRIPT]')[-1])


class AnyFormatSpeechOnlyTests(unittest.TestCase):
    def speak(self, body):
        return parse_section(parse_master_script('## INTRO & HOOK\n' + body)['intro'])['script']

    def test_unlabeled_cues_and_timestamps_are_not_spoken(self):
        self.assertEqual(self.speak('0:00-0:08 Logo sting, neon glow\nWelcome back to Vortex.\nFade to black\nLet us dive in.\n'),
                         'Welcome back to Vortex.\nLet us dive in.')

    def test_speaker_labels_and_quotes(self):
        self.assertEqual(self.speak('Visual: lion head reveal\nNarrator: "Welcome back."\nVO: Gameweek 17 is live.\nOn screen: title card\n'),
                         'Welcome back.\nGameweek 17 is live.')

    def test_one_line_animation_label_does_not_swallow_speech(self):
        self.assertEqual(self.speak('Animation: fade in\nWelcome back.\nTransition: wipe left\n'), 'Welcome back.')

    def test_real_sentences_starting_with_cue_words_are_kept(self):
        raw = 'Zoom out and look at the bigger picture here.\nShow me the numbers, because they matter.'
        self.assertEqual(self.speak(raw), raw)


class AgentOutputPasteTests(unittest.TestCase):
    """Plain (no ##) titles, extra report sections after the script, and one-line pastes."""

    def doc(self):
        body = [f"{t}\n\nAnimation:\nShow the Gabriel hero card.\n\nNarration:\nSection {i} words. Verdict: Hold or Buy.\n"
                for i, t in enumerate(TITLES, 1)]
        return ("I audited the folder.\n\n1. COMPLETE MACHINE-READABLE SCRIPT\n\n" + "\n".join(body) +
                "\n2. COMPLETE PRODUCTION STORYBOARD\n\nTimecodes at 60 FPS.\n\n8. DATA NOTES\n\n1. Folder: sourced from Drive.\n")

    def check(self, text):
        sections = require_locked_sections(parse_master_script(text))
        self.assertEqual(len(sections), 12)
        for number, value in enumerate(sections.values(), 1):
            self.assertEqual(' '.join(parse_section(value)['script'].split()), f'Section {number} words. Verdict: Hold or Buy.')

    def test_plain_titles_with_line_breaks_and_trailing_reports(self):
        self.check(self.doc())

    def test_plain_titles_pasted_as_one_line(self):
        self.check(' '.join(self.doc().split()))


class TimedChapterDiscoveryTests(unittest.TestCase):
    def doc(self):
        outline = '\n'.join('00:00 ' + title for title in TITLES)
        body = ('\n' + '=' * 72 + '\n').join(
            f'00:00 \u2013 00:40 | {title} (40s) \u2014 Board {i}\nAnimation: Show board {i}.\nNarration: Exact words {i}, unchanged.'
            for i, title in enumerate(TITLES, 1))
        return 'CHAPTERS\n' + outline + '\n====\n' + body

    def check(self, text):
        sections = require_locked_sections(parse_master_script(text))
        self.assertEqual(list(sections), list(TITLES.values()))
        for i, section in enumerate(sections.values(), 1):
            result = parse_section(section)
            self.assertEqual(' '.join(result['script'].split()), f'Exact words {i}, unchanged.')
            self.assertIn(f'Show board {i}.', result['directions']['animation'])
            self.assertIn(f'Board {i}', result['directions']['graphics'])

    def test_timed_chapters_multiline(self):
        self.check(self.doc())

    def test_timed_chapters_flattened(self):
        self.check(' '.join(self.doc().splitlines()))
