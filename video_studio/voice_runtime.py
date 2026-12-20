"""Read the exact reviewed WC/FH speech normalizer; never execute the notebook."""
import ast
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType

from wc_fh.tts_compat import install_official_web_name_compat
from video_studio.narration_settings import narration_contract


@lru_cache(maxsize=1)
def speech_module():
    root=Path(__file__).resolve().parents[1]
    source=(root/'wc_fh/v3/WC_FH_source.ipynb').read_bytes()
    lock=narration_contract()
    if hashlib.sha1(f'blob {len(source)}\0'.encode()+source).hexdigest()!=lock['source_notebook_blob']:
        raise ValueError('Reviewed narration notebook identity changed')
    cell=json.loads(source)['cells'][4]['source']
    if isinstance(cell,list):cell=''.join(cell)
    tree=ast.parse(cell)
    matches=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='write_text':
            target=n.func.value
            if isinstance(target,ast.BinOp) and isinstance(target.op,ast.Div) and isinstance(target.right,ast.Constant) and target.right.value=='tts_narration.py':
                matches.append(n)
    if len(matches)!=1 or not matches[0].args:
        raise ValueError('Reviewed speech literal not found')
    literal=ast.literal_eval(matches[0].args[0])
    if not isinstance(literal,str):raise ValueError('Invalid reviewed speech source')
    # Only the pinned, audited, standalone speech literal is loaded.
    module=ModuleType('studio_reviewed_tts_narration')
    exec(compile(literal,'WC-FH reviewed speech literal','exec'),module.__dict__)
    if module.VERSION!=lock['speech_normalizer_version']:
        raise ValueError('Approved speech normalizer version differs')
    module.prepare_tts=install_official_web_name_compat(module.prepare_tts)
    return module


def prepare_voice_review(text,bootstrap,player_ids,*,draft=False):
    """Drafts are for listening review; finals still require exact validation.

    Never log unresolved tokens, which may contain privately saved narration.
    Do not invent replacements or switch speakers for unresolved tokens.
    """
    mod=speech_module()
    result=mod.prepare_tts(text,bootstrap,player_ids)
    cleaned=result['tts_cleaned_narration']
    if not isinstance(cleaned,str) or not cleaned.strip():
        raise ValueError('Narration normalization produced empty text')
    unresolved=result['unresolved_tokens']
    passed=result['validation_passed'] is True and not unresolved
    if not passed and not draft:
        raise ValueError('Approved narration pronunciation validation failed')
    return cleaned, {'validation_passed':passed,'unresolved_count':len(unresolved)}


def prepare_voice(text,bootstrap,player_ids):
    return prepare_voice_review(text,bootstrap,player_ids)[0]


VOICE_RENDER_POLICY = "verbatim-tts-v1"

def prepare_verbatim_voice_review(text,bootstrap,player_ids,*,draft=False):
    """Preserve submitted text; normalizer results are diagnostics, not TTS input.

    A successful diagnostic does not validate the generated audio. Human audio
    review is still required, including pronunciation and exact wording.
    """
    if not isinstance(text,str) or not text.strip():
        raise ValueError("Narration is empty")
    normalized,diagnostic=prepare_voice_review(text,bootstrap,player_ids,draft=draft)
    return text,{"tts_input_policy":VOICE_RENDER_POLICY,
                 "normalizer_validation_passed":diagnostic["validation_passed"],
                 "unresolved_count":diagnostic["unresolved_count"],
                 "normalizer_would_change_text":normalized!=text,
                 "audio_review_required":True}
