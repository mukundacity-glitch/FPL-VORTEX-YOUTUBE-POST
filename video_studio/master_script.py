"""Parse one reusable master script without speaking production directions."""
import os
import re
import html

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
DURATION = r'\s*(?:[-|:–—]\s*)?\(?\d+(?:\.\d+)?\s*(?:seconds?|secs?|minutes?|mins?)(?:\s+\d+\s*(?:seconds?|secs?))?\)?\s*$'
# Production headings and standalone cue lines must never enter speech.
BLOCKS.update({'animation style':'ANIMATION','animation direction':'ANIMATION',
               'animation directions':'ANIMATION','visual direction':'GRAPHICS',
               'visual directions':'GRAPHICS','visual instructions':'GRAPHICS',
               'graphics layout':'GRAPHICS','player card layout':'GRAPHICS',
               'layout':'GRAPHICS','production settings':'GRAPHICS',
               'sound effects':'GRAPHICS','music':'GRAPHICS','duration':'TIMING',
               'camera movement':'ANIMATION','narration text':'SCRIPT',
               'spoken text':'SCRIPT','voice-over script':'SCRIPT'})
BLOCKS.update({'narrator': 'SCRIPT', 'vo': 'SCRIPT', 'v.o.': 'SCRIPT', 'host': 'SCRIPT',
               'speaker': 'SCRIPT', 'voice': 'SCRIPT', 'dialogue': 'SCRIPT', 'said': 'SCRIPT'})
LABELS = '|'.join(re.escape(k) for k in sorted(BLOCKS, key=len, reverse=True))
LABEL = re.compile(r'^\s*(?:#{1,6}\s*)?(?:[-•]\s*)?(?:\*\*|__)?(' + LABELS +
                   r')(?:\*\*|__)?\s*(?::\s*(?:\*\*|__)?\s*(.*)|\s*)$', re.I)


CUE_WORDS = (r'pause|beat|cut|cuts|zoom|pan|fade|wipe|swipe|dissolve|sfx|fx|whoosh|music|sound|'
             r'animation|animate|camera|transition|visual|visuals|graphic|graphics|on[- ]screen|b-?roll|'
             r'show|display|reveal|highlight|overlay|lower[- ]third|slide|scene|shot|text|logo|chart|'
             r'cue|vo|voice|sting|stinger|flash|glow|shake|bounce|spin|silence')
INLINE_CUE = re.compile(r'(?i)^\s*(?:' + CUE_WORDS + r')\b|^\s*\d+(?:\.\d+)?\s*(?:s|sec|secs|seconds?|ms)\s*$')


def strip_inline_cues(text):
    """Remove stage directions embedded inside spoken lines; never speak them."""
    text = re.sub(r'\[[^\]\n]*\]', '', text)
    text = re.sub(r'\{[^}\n]*\}', '', text)
    text = re.sub(r'<[^>\n]{1,120}>', '', text)
    text = re.sub(r'\(([^()\n]*)\)', lambda m: '' if INLINE_CUE.match(m[1]) else m[0], text)
    text = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', lambda m: '' if INLINE_CUE.match(m[1]) else m[0], text)
    text = re.sub(r'(?<![\w&])#[0-9A-Fa-f]{6}\b|(?<!\w)0x[0-9A-Fa-f]{6}\b', '', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    text = re.sub(r'[ \t]+([,.;:!?])', r'\1', text)
    return re.sub(r'(?m)[ \t]+$', '', text)


STRONG_CUE = re.compile(r'(?i)^(?:fade|cross-?fade|cuts?\s+(?:to|back)|match cut|zoom|pan\b|wipe|dissolve|transition|swipe|sfx|b-?roll|stinger?|sting\b|camera|overlay|lower[- ]third|title card|logo\b|whoosh|flash|glow|shake|bounce|push in|pull out|slow[- ]?mo|freeze frame|(?:text|chart|card|panel|graphic)\s+(?:appears|animates|pops|slides|builds|flips))')
WEAK_CUE = re.compile(r'(?i)^(?:show|display|reveal|highlight|slide|music|sound|animate|animation|visual|graphic|text|cue|scene|beat|pause)\b')
QUOTES = '"\u201c\u201d\u2018\u2019\''


def direction_line(line):
    """True for a whole line that is a production direction, not speech."""
    t = re.sub(r'^\s*(?:>+\s*)?(?:[-•*]\s+)?', '', line).strip().strip('*_ ').strip()
    if not t:
        return False
    if re.fullmatch(r'[\[({<].*[\])}>]', t):
        return True
    if re.fullmatch(r'(?:#[0-9A-Fa-f]{6}|0x[0-9A-Fa-f]{6})(?:\s*[,/]\s*(?:#[0-9A-Fa-f]{6}|0x[0-9A-Fa-f]{6}))*', t):
        return True
    if re.match(r'^\(?' + RANGE + r'\)?\s*(?:[-|:–—·]|\s)\s*\S', t) and not re.match(r'^\d{1,2}:\d{2}\s*(?:am|pm)\b', t, re.I):
        return True
    words = len(t.split())
    ends = bool(re.search(r'[.!?]["\u201d\']?$', t))
    if STRONG_CUE.match(t) and (not ends or words <= 6):
        return True
    if WEAK_CUE.match(t) and not ends and words <= 8:
        return True
    return False


def unquote(line):
    t = line.strip()
    if len(t) > 1 and t[0] in QUOTES and t[-1] in QUOTES:
        t = t[1:-1].strip()
    return re.sub(r'^\s*>+\s?', '', t) if t.startswith('>') else t


def spoken_plain(text):
    """Strip presentation syntax and embedded stage directions, not the speaker's words or numbers."""
    text = strip_inline_cues(html.unescape(text))
    text = '\n'.join(unquote(line) for line in text.split('\n') if not direction_line(line))
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', text)
    text = re.sub(r'\[([^\]]+)\]\((?:https?://)[^)]*\)', r'\1', text)
    text = re.sub(r'(?m)^\s*(?:[-•]\s+|#{1,6}\s+)', '', text)
    text = re.sub(r'(?<!\w)(?:\*\*|__|\*)(?=\S)|(?<=\S)(?:\*\*|__|\*)(?!\w)', '', text)
    text = re.sub(r'[\x60]+', '', text)
    # Unpaired asterisks from pasted Markdown are not words.
    text = text.replace('*','')
    return text.strip()


def label_line(line):
    # Icons/emoji, Markdown headings, emphasis and an optional descriptive
    # parenthesis are common in pasted production scripts.
    clean = re.sub(r'^\s*(?:#{1,6}\s*)?(?:[-•]\s*)?', '', line)
    clean = re.sub(r'^[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\s]+', '', clean)
    clean = re.sub(r'^(\*\*|__)([^*_\n]+?)\1(?=\s|:|$)', r'\2', clean)
    clean = re.sub(r'^[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\s]+', '', clean)
    clean = re.sub(r'^((?:'+LABELS+r'))\s*\([^)\n]+\)(?=\s*:|\s*$)', r'\1', clean, flags=re.I)
    clean = re.sub(r'^((?:'+LABELS+r'))\s*[-–—]\s*(?=\S)', r'\1: ', clean, flags=re.I)
    inline = re.match(r'^\s*(?:#{1,6}\s*)?(?:[-•]\s*)?(?:[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\s]*)?(?:\*\*|__)('+LABELS+r')(?:\*\*|__)\s+(\S.*)$', line, re.I)
    if inline and not inline[2].startswith(':'):
        clean = inline[1]+': '+inline[2]
    return clean


def production_heading(line):
    clean = re.sub(r'^\s*(?:#{1,6}\s*)?(?:[-•]\s*)?', '', line).strip()
    clean = clean.strip('*_ ').strip()
    # Cue headings may include time followed by a visual/action description.
    if re.match(r'^(?:\(?'+RANGE+r'\)?\s*(?:[·|:–—-]|\s)\s*\S)', clean):
        return 'ANIMATION'
    if re.match(r'(?i)^(?:animation|visuals?|graphics?|layout|camera|transition|on[- ]screen|sound effects?|music|production|player card)\b', clean):
        if re.match(r'^\s*(?:#{1,6}\s*|\*\*|__|\[)', line) or ':' in clean:
            return 'GRAPHICS'
    if re.match(r'^\s*(?:#{1,6}\s+|\*\*.+\*\*\s*$|__.+__\s*$)', line) and re.search(r'(?i)\b(?:reveal|cut to|fade|zoom|slide|show|display|panel|card|layout|timeline|cue)\b', clean):
        return 'ANIMATION'
    return None


def normalize(text):
    text = re.sub(r'^\s*#{1,6}\s*', '', text.strip())
    text = text.strip(' *#_[]:')
    text = re.sub(r'^' + NUMBER, '', text, flags=re.I)
    text = text.strip(' *#_[]:').replace('–', '-').replace('—', '-')
    return ' '.join(text.casefold().split())


def ranged_heading(line, headings):
    """Recognize a timed chapter heading and retain its visual note."""
    titles = '|'.join(re.escape(title).replace(r'\-', '[-\u2013\u2014]') for title in TITLES)
    duration = r'\(\s*\d+(?:\.\d+)?\s*(?:seconds?|secs?|s|minutes?|mins?|m)(?:\s*\d+\s*(?:seconds?|secs?|s))?\s*\)'
    pattern = (r'\s*(' + TIME + r'\s*(?:[-\u2013\u2014]|to)\s*' + TIME
               + r')\s*\|\s*(' + titles + r')\s*(?:' + duration
               + r')?\s*(?:[-\u2013\u2014:]\s*(.+?))?\s*')
    match = re.fullmatch(pattern, line, re.I)
    if not match:
        return None
    return headings.get(normalize(match.group(2))), [match.group(1)], match.group(3)

def heading(line, headings):
    ranged = ranged_heading(line, headings)
    if ranged:
        return ranged[:2]
    candidate = line.strip().strip('*_# ')
    candidate = re.sub(r'^' + NUMBER, '', candidate, flags=re.I)
    candidate = re.sub(DURATION, '', candidate, flags=re.I)
    candidate = re.sub(r'\s*\(\s*\d+(?:\.\d+)?\s*(?:s|m)(?:\s+\d+\s*s)?\s*\)\s*$', '', candidate, flags=re.I)
    timing = []
    def remove_time(match):
        timing.append(match.group(1))
        return ''
    candidate = re.sub(r'\s*[-|:–—]?\s*(?:timestamp|timing)\s*:\s*(' + RANGE + r')\s*$', remove_time, candidate, count=1, flags=re.I)
    candidate = re.sub(r'^\s*[\[(]?\s*(' + RANGE + r')\s*[\])]?\s*[-|:–—]?\s*',
                       remove_time, candidate, count=1, flags=re.I)
    candidate = re.sub(r'\s*[-|:–—]?\s*[\[(]?\s*(' + RANGE + r')\s*[\])]?\s*$',
                       remove_time, candidate, count=1, flags=re.I)
    if timing:
        candidate = candidate.lstrip('|').strip()
    return headings.get(normalize(candidate)), timing


def logical_lines(text):
    """Restore explicit structure when a single-line input flattens the paste."""
    text = html.unescape(text).replace('\r\n', '\n').replace('\r', '\n').replace('\ufeff', '')
    titles = '|'.join(re.escape(t).replace('–', '[-–—]') for t in TITLES)
    flattened = '\n' not in text.strip()
    timed_section = TIME + r'\s*(?:[-\u2013\u2014]|to)\s*' + TIME + r'\s*\|\s*(?:' + titles + r')'
    if flattened:
        if re.search(timed_section, text, re.I):
            text = re.sub(r'[ \t]*={3,}[ \t]*', '\n', text)
            text = re.sub(r'(?i)[ \t]+(?=' + timed_section + r'(?=\s*(?:\(|$|animation\s*:|narration\s*:)))', '\n', text)
        text = re.sub(r'(?i)[ \t]+(?=(?:#{1,6}\s+|\*\*|\[|' + NUMBER +
                      r')\s*(?:' + titles + r')(?=[\s*_\]:]|$))', '\n', text)
        text = re.sub(r'(?i)(?<!\d\.)(?<!\d\))(?<![#*\]])[ \t]+(?=(?:' + titles + r')[ \t]+(?:\*\*|__)?(?:' + LABELS + r')(?:\*\*|__)?\s*:)', '\n', text)
        text = re.sub(r'(?i)[ \t]+(?=(?:\*\*|__)?(?:' + LABELS +
                      r')(?:\*\*|__)?\s*:)', '\n', text)
    lines = text.splitlines()
    if not flattened:
        for i, line in enumerate(lines):
            if not re.fullmatch(r'\s*CHAPTERS\s*', line, re.I):
                continue
            j = i + 1
            saw_entry = False
            while j < len(lines):
                item = lines[j].strip()
                if not item or re.fullmatch(r'={3,}', item):
                    j += 1
                    continue
                if re.fullmatch(TIME + r'\s+(?:' + titles + r')', item, re.I):
                    saw_entry = True
                    j += 1
                    continue
                break
            if saw_entry and j < len(lines) and re.match(r'^\s*' + timed_section, lines[j], re.I):
                lines = lines[:i] + lines[j:]
            break
    return lines


TRAILER = re.compile(r"(?:(?<=\s)|^)(?:\d{1,2}\.\s+(?=[A-Z]{3})[A-Z0-9&/,'\u2013-]+(?:\s+[A-Z0-9&/,'\u2013-]+)+\b|DATA NOTES\b)")


def cut_trailer(text):
    """Remove numbered all-caps report headings (and DATA NOTES) that follow the final section."""
    last = None
    for found in re.finditer(r'(?i)FINAL THOUGHTS', text):
        last = found
    if last:
        tail = TRAILER.search(text, last.end())
        if tail:
            return text[:tail.start()].rstrip()
    return text


def parse_master_script(text):
    text = cut_trailer(text)
    if not text.strip():
        raise ScriptFormatError('No script supplied and no saved script available.')
    headings = {normalize(title): key for title, key in TITLES.items()}
    headings.update(ALIASES)
    sections = {}
    current = None
    block = 'SCRIPT'
    pending = []
    explicit_spoken = set()
    lines=logical_lines(text)
    has_chapter_headings=any(heading(line,headings)[0] for line in lines)
    for line in lines:
        key, timing = heading(line, headings)
        if key:
            current = key
            sections.setdefault(key, {})
            block = 'SCRIPT'
            if timing:
                sections[key].setdefault('TIMING', []).extend(timing)
            ranged = ranged_heading(line, headings)
            if ranged and ranged[2]:
                sections[key].setdefault('GRAPHICS', []).append(ranged[2])
            continue
        if not line.strip() or re.fullmatch(r'\s*(?:={3,}|---+|___+|\*\*\*+|\x60{3,}(?:\w+)?)\s*', line):
            continue
        label = re.fullmatch(r'\s*(?:#{1,6}\s*)?\[([^]]+)\]\s*', line)
        inline = LABEL.match(line) or LABEL.match(label_line(line))
        if not inline:
            inline = LABEL.match(line.strip().strip('*_ '))
        named = BLOCKS.get(label[1].strip().casefold()) if label else (
            BLOCKS.get(inline[1].strip().casefold()) if inline else None)
        if current is None:
            if has_chapter_headings:
                pending.append(line)
                continue
            if named:
                current = 'intro'
                sections.setdefault(current, {})
            else:
                pending.append(line)
                continue
        if named:
            block = named
            if block == 'SCRIPT' and current not in explicit_spoken:
                implicit = sections[current].pop('SCRIPT', [])
                if implicit:
                    sections[current].setdefault('GRAPHICS', []).extend(implicit)
                explicit_spoken.add(current)
            if inline and inline[2]:
                sections[current].setdefault(block, []).append(inline[2])
                if block != 'SCRIPT':
                    block = 'SCRIPT'
        elif re.fullmatch(r'\s*[\[(]?' + RANGE + r'[\])]?\s*', line.strip().strip('*_# '), re.I):
            sections[current].setdefault('TIMING', []).append(line.strip().strip('*_# '))
        elif block == 'SCRIPT' and re.match(r'^\s*[-•*]?\s*\(?' + RANGE + r'\)?\s*(?:[·|:–—-]|\s)\s*\S', line) and direction_line(line):
            sections[current].setdefault('ANIMATION', []).append(line)
        elif production_heading(line):
            block = production_heading(line)
            sections[current].setdefault(block, []).append(line)
        elif label:
            block = 'GRAPHICS'
            sections[current].setdefault(block, []).append(line)
        elif block == 'SCRIPT' and direction_line(line):
            sections[current].setdefault('ANIMATION', []).append(line)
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
        if 'SCRIPT' in populated:
            populated['SCRIPT'] = spoken_plain(populated['SCRIPT'])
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


def require_locked_sections(sections):
    if tuple(sections) != tuple(TITLES.values()):
        missing = [title for title, key in TITLES.items() if key not in sections]
        raise ScriptFormatError('Master script must contain all 12 locked sections in order. Missing: ' + (', '.join(missing) or 'none; check order'))
    return sections


def main():
    try:
        sections = require_locked_sections(parse_master_script(os.environ.pop('STUDIO_MASTER_SCRIPT', '')))
    except ValueError:
        raise SystemExit('Master script missing or invalid. Check saved script and slide headings.') from None
    for key in episode_inputs.SCRIPT_ORDER:
        os.environ['STUDIO_' + key.upper()] = sections.get(key, '')
    episode_inputs.main()


if __name__ == '__main__':
    main()
