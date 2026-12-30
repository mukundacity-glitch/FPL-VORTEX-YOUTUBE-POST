"""Day 2-only bright broadcast palette and reproducible local typefaces."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

INK = '#37003C'
GREEN = '#00F578'
CYAN = '#00DDEB'
VIOLET = '#9636F2'
SURFACE = '#F7F8FC'
CARD_PALETTE = {'bg': '#00E7AE', 'panel': '#F7F8FC', 'muted': '#563653',
                'gold': '#7909C5', 'green': '#007D5A', 'white': INK, 'blue': '#5475DB'}
_FONT_HASHES = {
    'Outfit-Bold.ttf': 'ab4128f21f2aa3e76298c30288f7e5b99ebacff4bd608aa8866ce919d00586de',
    'Outfit-Medium.ttf': '0ce5c22a10273bc06bb7b3d7bdbbcd8d4a6840ca4539ab2076e921aeda5a5faa',
}

def script_fonts():
    """Bundled OFL fonts: no network fetch or shared design changes during production."""
    root = Path(__file__).with_name('assets')
    paths = []
    for name,digest in _FONT_HASHES.items():
        path = root / name
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Day 2 typeface checksum mismatch')
        paths.append(path)
    return paths

@lru_cache(maxsize=4)
def _gradient(size):
    """Render once per resolution; cached frame is never mutated by callers."""
    # Script saving imports this module before Pillow is installed.
    from PIL import Image
    w,h = size
    gradient = Image.new('RGB',(256,1))
    gradient.putdata([(0, round(245+(221-245)*i/255), round(120+(235-120)*i/255))
                      for i in range(256)])
    return gradient.resize((w,h),Image.Resampling.BICUBIC).convert('RGBA')

def gradient_background(size):
    return _gradient(size).copy()

# Relative within each displayed series, not a claim about absolute player quality.
BAR_COLOURS = {'high':'#007D5A','mid':'#D28B05','low':'#B92B49','level':'#5475DB'}
def relative_band(value, values):
    if value < 0:
        return 'low'
    lo, hi = min(values), max(values)
    if hi == lo:
        return 'level'
    fraction = (value - lo) / (hi - lo)
    return 'high' if fraction >= 2/3 else 'low' if fraction < 1/3 else 'mid'
