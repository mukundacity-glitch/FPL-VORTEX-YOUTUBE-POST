"""Per-section workflow inputs: one narration box and one animation box per slide.

Narration boxes are spoken verbatim. Animation boxes are never spoken; they only
guide which cards appear. Both are assembled into the locked 12-section master
script, so the rest of the pipeline is unchanged.
"""
from video_studio.master_script import TITLES

SECTIONS = [(key, title) for title, key in TITLES.items()]


def input_names(index, key):
    stem = f's{index:02d}_{key}'
    return stem + '_narration', stem + '_animation'


def all_input_names():
    return [n for i, (key, _t) in enumerate(SECTIONS, 1) for n in input_names(i, key)]


def assemble_master_script(inputs):
    """Build the master script from the per-section boxes; '' when every box is blank."""
    inputs = inputs or {}
    parts, used = [], False
    for index, (key, title) in enumerate(SECTIONS, 1):
        narration_id, animation_id = input_names(index, key)
        narration = ' '.join(str(inputs.get(narration_id, '') or '').split())
        animation = ' '.join(str(inputs.get(animation_id, '') or '').split())
        block = [f'## {title}']
        if animation:
            block += ['Animation:', animation]
            used = True
        if narration:
            block += ['Narration:', narration]
            used = True
        parts.append('\n'.join(block))
    return '\n\n'.join(parts) + '\n' if used else ''


def workflow_input_yaml():
    lines = []
    for index, (key, title) in enumerate(SECTIONS, 1):
        narration_id, animation_id = input_names(index, key)
        label = f'{index:02d} {title}'.replace("'", '')
        lines += [f"      {narration_id}:",
                  f"        description: '{label} - NARRATION (spoken exactly as pasted; no stage directions)'",
                  "        required: false", "        type: string",
                  f"      {animation_id}:",
                  f"        description: '{label} - ANIMATION guide (not spoken; name players and cards to show)'",
                  "        required: false", "        type: string"]
    return '\n'.join(lines) + '\n'
