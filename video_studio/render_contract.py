"""Strict manual script settings and native render profiles for Manual Studio."""
from __future__ import annotations

import re
from pathlib import Path
import json
from video_studio.speech_text import clean_spoken, require_speech_only

PROFILES = {'draft': {'width': 854, 'height': 480, 'fps': 10},
            'final': {'width': 3840, 'height': 2160, 'fps': 30}}
HEADINGS = {'SCRIPT', 'ANIMATION', 'NARRATION', 'TIMING', 'TRANSITION', 'GRAPHICS'}
HEADER = re.compile(r'^\s*\[([A-Za-z_ ]+)\]\s*$', re.MULTILINE)


def render_profile(name):
    if name not in PROFILES:
        raise ValueError('Unknown Studio render profile.')
    return dict(PROFILES[name], name=name, native_canvas=True)


def _signed_value(value, unit, low, high):
    match = re.fullmatch(r'([+-]?\d+)\s*'+re.escape(unit), value.strip(), re.I)
    if not match or not low <= int(match[1]) <= high:
        raise ValueError('Invalid narration setting.')
    return f'{int(match[1]):+d}{unit}'


def parse_section(text, *, defaults=None):
    """Keep exact spoken words and separate non-spoken directions. No execution."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Empty section.')
    defaults = dict(defaults or {'voice': 'en-GB-RyanNeural', 'rate': '+7%', 'pitch': '+0Hz', 'volume': '+0%'})
    matches = list(HEADER.finditer(text))
    if not matches:
        return {'script': require_speech_only(clean_spoken(text)), 'narration': defaults, 'directions': {}, 'unresolved': []}
    if any(m[1].strip().upper() not in HEADINGS for m in matches):
        raise ValueError('Unknown section instruction heading.')
    blocks = {}
    prefix = text[:matches[0].start()].strip()
    if prefix:
        blocks['SCRIPT'] = prefix
    for i,m in enumerate(matches):
        key = m[1].strip().upper()
        if key in blocks:
            raise ValueError('Repeated section instruction heading.')
        stop = matches[i+1].start() if i+1 < len(matches) else len(text)
        blocks[key] = text[m.end():stop].strip('\r\n ')
    script = blocks.pop('SCRIPT', '')
    if not script.strip():
        raise ValueError('A section with instructions requires spoken script.')
    directions = {k.lower():v for k,v in blocks.items() if k != 'NARRATION' and v.strip()}
    unresolved = list(directions)
    for line in blocks.get('NARRATION', '').splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(':')
        key = key.strip().casefold(); value = value.strip()
        if not sep or not value:
            raise ValueError('Narration settings require key: value.')
        if key == 'voice':
            if value.casefold() not in ('ryan', 'en-gb-ryanneural'):
                raise ValueError('Only the approved Ryan voice is supported.')
            defaults['voice'] = 'en-GB-RyanNeural'
        elif key == 'rate':
            defaults[key] = _signed_value(value, '%', -50, 100)
        elif key == 'pitch':
            defaults[key] = _signed_value(value, 'Hz', -50, 50)
        elif key == 'volume':
            defaults[key] = _signed_value(value, '%', -100, 100)
        else:
            directions['narration_'+key] = value
            unresolved.append('narration_'+key)
    return {'script':require_speech_only(clean_spoken(script)), 'narration':defaults, 'directions':directions, 'unresolved':unresolved}


def prepare_sections(scripts, profile, lock):
    output = {}
    for key, text in scripts.items():
        if not text.strip():
            continue
        # Existing mapping: opening enhanced, editorial/default standard.
        settings = dict(lock['profiles']['enhanced' if key == 'intro' else 'standard'], voice=lock['voice'])
        output[key] = parse_section(text, defaults=settings)
    if not output:
        raise ValueError('Enter at least one section before running Studio.')
    return {'render_profile':render_profile(profile), 'sections':output,
            'scripts':{k:v['script'] for k,v in output.items()},
            'unresolved_sections':[k for k,v in output.items() if v['unresolved']]}
