"""Narrow, source-checked production notebook adapters."""
from __future__ import annotations
import ast


def patch_voice_profile(source: str) -> str:
    from design_system.theme import enabled
    if not enabled():
        return source
    tree = ast.parse(source)
    matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "vx_narration_profile"]
    if len(matches) != 1:
        raise ValueError("Expected one WC-FH voice selector")
    node = matches[0]
    old = ast.get_source_segment(source, node)
    if old is None or "VX_INTRO_TTS_PROFILE" not in old or "VX_FIXED_TTS_PROFILE" not in old:
        raise ValueError("WC-FH voice selector changed; review required")
    replacement = """def vx_narration_profile(segment):
    from design_system.voice import wc_fh_scene_profile
    name, profile = wc_fh_scene_profile(vx_narration_scene(segment).get('visual_type', ''))
    if name != VX_TTS_VOICE:
        raise RuntimeError('Pinned WC-FH voice mismatch')
    return profile
"""
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = [replacement]
    return "".join(lines)
