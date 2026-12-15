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


def normalize(text):
    text = re.sub(r'^\s*#{1,6}\s*', '', text.strip())
    text = re.sub(r'^\s*(?:\d+[.)-]\s*|slide\s+\d+\s*[:.-]\s*)', '', text, flags=re.I)
    text = text.strip(' *#[]:').replace('–', '-').replace('—', '-')
    return ' '.join(text.casefold().split())


def parse_master_script(text):
    if not text.strip():
        raise ValueError('Save a master script before running Studio.')
    headings = {normalize(title): key for title, key in TITLES.items()}
    sections = {}
    current = None
    block = 'SCRIPT'
    for line in text.splitlines():
        key = headings.get(normalize(line))
        if key:
            if key in sections:
                raise ValueError('Duplicate slide heading.')
            current = key
            sections[key] = {}
            block = 'SCRIPT'
            continue
        if current is None:
            if not line.strip() or normalize(line) == 'vortex studio - master script':
                continue
            raise ValueError('Start with a recognized Studio slide heading.')
        # Accept "Narration: words", "[ANIMATION]", or Markdown labels.
        label = re.fullmatch(r'\s*(?:#{1,6}\s*)?\[([^]]+)\]\s*', line)
        inline = re.match(r'^\s*(?:#{1,6}\s*)?\*{0,2}([A-Za-z ]+?)\*{0,2}:\*{0,2}\s*(.*)$', line)
        named = BLOCKS.get((label[1] if label else inline[1] if inline else '').strip().casefold())
        if named:
            block = named
            if inline and inline[2]:
                sections[current].setdefault(block, []).append(inline[2])
        elif label:
            raise ValueError('Unrecognized instruction heading.')
        else:
            sections[current].setdefault(block, []).append(line)
    output = {}
    for key, blocks in sections.items():
        populated = {name: '\n'.join(lines).strip() for name, lines in blocks.items() if '\n'.join(lines).strip()}
        if not populated:
            continue
        if not populated.get('SCRIPT'):
            raise ValueError('Every nonempty slide needs spoken narration.')
        if set(populated) == {'SCRIPT'}:
            output[key] = populated['SCRIPT']
        else:
            output[key] = '\n'.join('[' + name + ']\n' + value for name, value in populated.items())
    if not output:
        raise ValueError('No narration in master script.')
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
