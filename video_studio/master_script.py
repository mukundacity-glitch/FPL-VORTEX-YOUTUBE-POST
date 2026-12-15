"""Parse one reusable master script without speaking production directions."""
import os
import re

from video_studio import episode_inputs

TITLES = {
    'INTRO & HOOK': 'intro',
    'INTRO BRIEF / WHY?': 'intro_brief',
    'MY GAMEWEEK REVIEW': 'review',
    'TEAM STATISTICS': 'team_stats',
    'TOP xG PLAYERS': 'xg',
    'DEFCON MONSTERS': 'defcon',
    'GAME STATE ANALYSIS': 'game_state',
    'OPPONENT EXPLOIT MATRIX': 'opponent_exploit',
    'TRANSFER MARKET & OWNERSHIP': 'ownership',
    'TOP xPts – NEXT 6 GAMEWEEKS': 'next6_xpts',
    'CHIP STRATEGY': 'chip_strategy',
    'FINAL THOUGHTS': 'final',
}
BLOCKS = {
    'script': 'SCRIPT', 'narration': 'SCRIPT', 'timestamp': 'TIMING',
    'timestamps': 'TIMING', 'timing': 'TIMING', 'animation': 'ANIMATION',
    'graphics': 'GRAPHICS', 'graphics instructions': 'GRAPHICS',
    'transition': 'TRANSITION', 'voice settings': 'NARRATION',
    'narration settings': 'NARRATION',
}


class ScriptFormatError(ValueError):
    """Static diagnostics: never include script content."""


ALIASES = {
    'intro': 'intro', 'hook': 'intro', 'introduction': 'intro',
    'intro and hook': 'intro', 'intro brief': 'intro_brief', 'why': 'intro_brief',
    'gameweek review': 'review', 'my gw review': 'review',
    'team stats': 'team_stats', 'top xg': 'xg', 'defcon': 'defcon',
    'game state': 'game_state', 'opponent exploit': 'opponent_exploit',
    'transfer market': 'ownership', 'ownership': 'ownership',
    'top xpts': 'next6_xpts', 'next 6 gameweeks': 'next6_xpts',
    'top xpts - next six gameweeks': 'next6_xpts',
    'chip planning': 'chip_strategy', 'outro': 'final', 'conclusion': 'final',
}
BLOCKS.update({'voiceover': 'SCRIPT', 'voice over': 'SCRIPT', 'voice-over': 'SCRIPT',
               'spoken narration': 'SCRIPT', 'narration script': 'SCRIPT',
               'time': 'TIMING', 'visuals': 'GRAPHICS', 'visual': 'GRAPHICS',
               'on screen': 'GRAPHICS', 'on-screen': 'GRAPHICS',
               'on-screen text': 'GRAPHICS', 'animation instructions': 'ANIMATION',
               'animation cues': 'ANIMATION', 'camera': 'ANIMATION'})
TIME = r'\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?'
RANGE = TIME + r'(?:\s*(?:-|–|—|to|→)\s*' + TIME + r')?'
NUMBER = r'(?:(?:slide|scene|section)\s+\d+\s*[:.)\-–—]?\s*|\d{1,2}\s*[.)\-–—]\s*)'
LABELS = '|'.join(re.escape(k) for k in sorted(BLOCKS, key=len, reverse=True))
LABEL = re.compile(r'^\s*(?:#{1,6}\s*)?(?:[-•]\s*)?(?:\*\*|__)?(' + LABELS +
                   r')(?:\*\*|__)?\s*:\s*(?:\*\*|__)?\s*(.*)$', re.I)


def normalize(text):
    text = re.sub(r'^\s*#{1,6}\s*', '', text.strip())
    text = text.strip(' *#_[]:')
    text = re.sub(r'^' + NUMBER, '', text, flags=re.I)
    text = text.strip(' *#_[]:').replace('–', '-').replace('—', '-')
    return ' '.join(text.casefold().split())


def heading(line, headings):
    candidate = line.strip().strip('*_# ')
    candidate = re.sub(r'^' + NUMBER, '', candidate, flags=re.I)
    timing = []
    def remove_time(match):
        timing.append(match.group(1))
        return ''
    candidate = re.sub(r'^\s*[\[(]?\s*(' + RANGE + r')\s*[\])]?\s*[-|:–—]?\s*',
                       remove_time, candidate, count=1, flags=re.I)
    candidate = re.sub(r'\s*[-|:–—]?\s*[\[(]?\s*(' + RANGE + r')\s*[\])]?\s*$',
                       remove_time, candidate, count=1, flags=re.I)
    return headings.get(normalize(candidate)), timing


def logical_lines(text):
    """Restore explicit structure when a single-line input flattens the paste."""
    text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\ufeff', '')
    titles = '|'.join(re.escape(t).replace('–', '[-–—]') for t in TITLES)
    flattened = '\n' not in text.strip()
    if flattened:
        text = re.sub(r'(?i)[ \t]+(?=(?:#{1,6}\s+|\*\*|\[|' + NUMBER +
                      r')\s*(?:' + titles + r')(?=[\s*_\]:]|$))', '\n', text)
        text = re.sub(r'(?i)[ \t]+(?=(?:' + titles + r')\s+(?:' + LABELS +
                      r')\s*:)', '\n', text)
        text = re.sub(r'(?i)[ \t]+(?=(?:\*\*|__)?(?:' + LABELS +
                      r')(?:\*\*|__)?\s*:)', '\n', text)
    return text.splitlines()


def parse_master_script(text):
    if not text.strip():
        raise ScriptFormatError('No script supplied and no saved script available.')
    headings = {normalize(title): key for title, key in TITLES.items()}
    headings.update(ALIASES)
    sections = {}
    current = None
    block = 'SCRIPT'
    pending = []
    for line in logical_lines(text):
        key, timing = heading(line, headings)
        if key:
            current = key
            sections.setdefault(key, {})
            block = 'SCRIPT'
            if timing:
                sections[key].setdefault('TIMING', []).extend(timing)
            continue
        if not line.strip() or re.fullmatch(r'\s*(?:---+|___+|\*\*\*+|\x60{3,}(?:\w+)?)\s*', line):
            continue
        label = re.fullmatch(r'\s*(?:#{1,6}\s*)?\[([^]]+)\]\s*', line)
        inline = LABEL.match(line)
        named = BLOCKS.get(label[1].strip().casefold()) if label else (
            BLOCKS.get(inline[1].strip().casefold()) if inline else None)
        if current is None:
            if named:
                current = 'intro'
                sections.setdefault(current, {})
            else:
                pending.append(line)
                continue
        if named:
            block = named
            if inline and inline[2]:
                sections[current].setdefault(block, []).append(inline[2])
        elif re.fullmatch(r'\s*[\[(]?' + RANGE + r'[\])]?\s*', line, re.I):
            sections[current].setdefault('TIMING', []).append(line.strip())
        elif label:
            block = 'GRAPHICS'
            sections[current].setdefault(block, []).append(line)
        else:
            sections[current].setdefault(block, []).append(line)
    if not sections:
        sections['intro'] = {'SCRIPT': pending}
    output = {}
    for key, blocks in sections.items():
        populated = {name: '\n'.join(lines).strip() for name, lines in blocks.items()
                     if '\n'.join(lines).strip()}
        if not populated:
            continue
        if not populated.get('SCRIPT'):
            raise ScriptFormatError('A slide has directions but no spoken narration. Add Narration: before spoken words.')
        if set(populated) == {'SCRIPT'}:
            output[key] = populated['SCRIPT']
        else:
            for name in populated:
                if name != 'SCRIPT':
                    populated[name] = re.sub(r'(?m)^\s*\[([A-Za-z_ ]+)\]\s*$', r'Cue: \1', populated[name])
            output[key] = '\n'.join('[' + name + ']\n' + value for name, value in populated.items())
    if not output:
        raise ScriptFormatError('No spoken narration found in the master script.')
    return output


def main():
    try:
        sections = parse_master_script(os.environ.pop('STUDIO_MASTER_SCRIPT', ''))
    except ValueError:
        raise SystemExit('Master script missing or invalid. Check saved script and slide headings.') from None
    for key in episode_inputs.SCRIPT_ORDER:
        os.environ['STUDIO_' + key.upper()] = sections.get(key, '')
    episode_inputs.main()


if __name__ == '__main__':
    main()
