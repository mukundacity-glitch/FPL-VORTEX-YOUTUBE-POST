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
        with self.assertRaisesRegex(ValueError,'explicit Narration'):
            parse_master_script('INTRO\nWords mixed with instructions.\nAnimation: Fade.')

    def test_multiline_mixed_paste_keeps_words_and_directions_separate(self):
        s = """## 1. INTRO & HOOK
🎙️ **Narration:** Is it time to sell **Isak**?
- Buy _Calvert-Lewin_ — he's priced at £6.4m.
*** 
[00:05]
- Show the player card.
**NARRATION:** He gained -4 points. [Cut to table] Let's look ahead.
**Animation:** Reveal the graph. **Narration:** Keep your transfer flexible.
Our target is GW16–21. Graphics: Two-column board.
Narration: That's the plan."""
        out=parse_section(parse_master_script(s)['intro'])
        self.assertEqual(out['script'],"Is it time to sell Isak?\nBuy Calvert-Lewin, he's priced at £6.4m.\nHe gained -4 points.  Let's look ahead.\nKeep your transfer flexible.\nOur target is GW16–21.\nThat's the plan.")
        self.assertIn('[Cut to table]',out['directions']['animation'])
        self.assertIn('Show the player card',out['directions']['animation'])
        self.assertIn('Two-column board',out['directions']['graphics'])
        self.assertIn('00:05',out['directions']['timing'])

    def test_all_twelve_chapters_exclude_markup_and_instructions(self):
        s='\n'.join(f'## {i}. {title}\n**NARRATION:** **Exact** words {i}.\n---\n**Animation:** Show the board.\n**Graphics:** Render cards.' for i,title in enumerate(TITLES,1))
        output=require_locked_sections(parse_master_script(s))
        for i,section in enumerate(output.values(),1):
            part=parse_section(section)
            self.assertEqual(part['script'],f'Exact words {i}.')
            self.assertEqual(part['directions']['animation'],'Show the board.')
            self.assertEqual(part['directions']['graphics'],'Render cards.')
