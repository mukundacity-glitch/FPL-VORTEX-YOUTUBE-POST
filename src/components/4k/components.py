"""Clean-room Day 3 graphics: display verified payload values, never predict."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont, ImageColor


def number(value, digits=1, suffix='', signed=False):
    if value is None:
        return 'N/A'
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError('Invalid numeric payload value')
    return f'{value:+,.{digits}f}{suffix}' if signed else f'{value:,.{digits}f}{suffix}'


def candidate_rows(payload, limit):
    if not 1 <= limit <= 6:
        raise ValueError('Chart limit must be 1–6')
    return payload['model_candidates'][:limit]


class BroadcastFrame4K:
    def __init__(self, payload, config, root, design_root, allow_upscale=False):
        self.payload, self.config = payload, config
        self.root, self.design_root = Path(root), Path(design_root)
        import json
        self.tokens = json.loads((self.design_root / 'tokens.json').read_text())
        self.colors = self.tokens['colors']
        self.width, self.height, self.fps = (config[k] for k in ('width', 'height', 'fps'))
        if (self.width, self.height) != (3840, 2160) or self.fps not in (30,60):
            raise ValueError('Expected 3840×2160 / 30 or 60fps')
        self.x0, self.y0, self.x1, self.y1 = config['safe_box']
        if not (0 < self.x0 < self.x1 < self.width and 0 < self.y0 < self.y1 < self.height):
            raise ValueError('Invalid content safe box')
        self.template = next((self.root / p for p in config['template_aliases'] if (self.root / p).is_file()), None)
        if self.template is None:
            raise FileNotFoundError('Upload the configured Day 3 template PNG')
        with Image.open(self.template) as src:
            if src.format != 'PNG' or abs(src.width / src.height - 16 / 9) > .01:
                raise ValueError('Expected a 16:9 PNG template')
            self.native_template = src.size == (self.width, self.height)
            if not self.native_template:
                raise ValueError('Native 3840×2160 template required; no raster upscaling')
            self.background = src.convert('RGB')
        self.fonts = {}

    def font(self, role, size):
        key = role, size
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(str(self.design_root / 'fonts' / self.config['font_files'][role]), size)
        return self.fonts[key]

    def text(self, draw, x, y, value, max_width, size=68, role='label', color='white', anchor='lt'):
        value = str(value)
        for px in range(size, 47, -2):
            font = self.font(role, px)
            if draw.textlength(value, font=font) <= max_width:
                break
        else:
            raise ValueError(f'Label does not fit: {value}')
        box = draw.textbbox((x, y), value, font=font, anchor=anchor)
        if box[0] < self.x0 or box[2] > self.x1 or box[1] < self.y0 or box[3] > self.y1:
            raise ValueError(f'Label outside content safe box: {value}')
        draw.text((x, y), value, font=font, fill=self.colors[color], anchor=anchor)

    def base(self, title, subtitle):
        image = self.background.copy().convert('RGBA')
        overlay = Image.new('RGBA', image.size)
        d = ImageDraw.Draw(overlay)
        navy = ImageColor.getrgb(self.colors['navy'])
        cyan = ImageColor.getrgb(self.colors['cyan'])
        d.rectangle((self.x0, self.y0, self.x1, self.y1), fill=(*navy, self.config['tint_alpha']))
        d.rectangle((self.x0, self.y0, self.x1, self.y0 + 5), fill=(*cyan, self.config['glow_alpha']))
        image = Image.alpha_composite(image, overlay).convert('RGB')
        d = ImageDraw.Draw(image)
        self.text(d, self.x0+35, self.y0+25, f"GW{self.payload['meta']['gameweek']}  |  {title}", self.x1-self.x0-70, 124, 'title', 'white')
        d.rectangle((self.x0+7,self.y0+25,self.x0+16,self.y0+137),fill=self.colors['gold'])
        self.text(d, self.x0+35, self.y0+165, subtitle, self.x1-self.x0-70, 54, color='grey_text')
        return image, d

    def line(self, draw, y):
        draw.line((self.x0+35, y, self.x1-35, y), fill=self.colors['grey'], width=3)


def row_reveal(progress, index, count):
    """Stagger bars inside the supplied interval and settle all rows at its end."""
    delay = .055
    span = 1 - delay * (count - 1)
    phase = max(0, min(1, (progress - index * delay) / span))
    return 1 - (1 - phase) ** 3


class EdgeComparisonChart4K:
    def __init__(self, payload, limit=5, cutoff_xpts=None):
        self.rows = candidate_rows(payload, limit)
        self.cutoff_xpts = cutoff_xpts

    def render(self, frame, progress=1):
        progress = max(0, min(1, progress))
        image, d = frame.base('MODEL COMPARISON', 'Top model candidates ranked by upstream xPts')
        scale = max([1.0] + [p['xPts'] for p in self.rows if p['xPts'] is not None] + ([self.cutoff_xpts] if self.cutoff_xpts is not None else []))
        x = frame.x0
        frame.text(d, x+35, 590, 'PLAYER', 900, 50, color='grey_text')
        frame.text(d, x+2050, 590, 'xPts', 190, 50, color='grey_text', anchor='rt')
        frame.text(d, x+2410, 590, 'npxGI/90', 300, 50, color='grey_text', anchor='rt')
        frame.text(d, frame.x1-40, 590, 'OWN %', 300, 50, color='grey_text', anchor='rt')
        for i, p in enumerate(self.rows):
            y = 660 + 155*i
            frame.text(d, x+35, y, f"{i+1:02d}  {p['player']}", 990, 76, 'name')
            xp = p['xPts']
            d.rounded_rectangle((x+1070, y+24, x+1840, y+58), radius=8, fill=frame.colors['navy'])
            if xp is not None and xp > 0:
                length = int(770*xp/scale*row_reveal(progress, i, len(self.rows)))
                if length:
                    d.rounded_rectangle((x+1070, y+24, x+1070+length, y+58),
                                        radius=min(8,length//2), fill=frame.colors['cyan'])
            if self.cutoff_xpts is not None:
                cx = x+1070+int(770*self.cutoff_xpts/scale)
                d.line((cx, y+8, cx, y+75), fill=frame.colors['gold'], width=4)
            frame.text(d, x+2050, y+3, number(xp, 1), 190, 72, 'name', 'cyan', 'rt')
            frame.text(d, x+2410, y+8, number(p.get('npxGI_per90'), 2), 235, 64, 'name', anchor='rt')
            frame.text(d, frame.x1-40, y+8, number(p.get('ownership_pct'), 1, '%'), 300, 64, 'name', anchor='rt')
            frame.line(d, y+130)
        return image


class RiskAndCardChart4K:
    def __init__(self, payload, limit=5):
        self.rows = candidate_rows(payload, limit)

    def render(self, frame, progress=1):
        progress = max(0, min(1, progress))
        image, d = frame.base('MARKET & CARD WATCH', 'Top model candidates | Observed price pressure is not a probability')
        x = frame.x0
        vals = [p.get('price_change_momentum', {}).get('price_pressure_pct') for p in self.rows]
        scale = max([100.0] + [abs(v) for v in vals if v is not None])
        frame.text(d, x+35, 590, 'PLAYER', 900, 50, color='grey_text')
        frame.text(d, x+2080, 590, 'PRICE PRESSURE', 520, 50, color='grey_text', anchor='rt')
        frame.text(d, x+2350, 590, 'YC', 210, 50, color='grey_text', anchor='rt')
        frame.text(d, frame.x1-40, 590, 'NET GW', 390, 50, color='grey_text', anchor='rt')
        for i, (p, pressure) in enumerate(zip(self.rows, vals)):
            y = 660 + 155*i
            m = p.get('price_change_momentum', {})
            frame.text(d, x+35, y, p['player'], 920, 76, 'name')
            center = x+1380
            d.line((center, y+2, center, y+90), fill=frame.colors['grey_text'], width=4)
            if pressure is not None and pressure != 0:
                end = center+int(330*pressure/scale*row_reveal(progress, i, len(self.rows)))
                d.rectangle((min(center,end), y+24, max(center,end), y+58), fill=frame.colors['green' if pressure > 0 else 'red'])
            frame.text(d, x+2080, y+4, number(pressure, 1, '%', True), 330, 68, 'name', anchor='rt')
            yc = p.get('yellow_card_display')
            if yc is None:
                yc = number(p.get('yellow_cards'), 0)
            frame.text(d, x+2350, y+4, yc, 210, 66, 'name', 'yellow', 'rt')
            frame.text(d, frame.x1-40, y+4, number(m.get('net_transfers_event'), 0, signed=True), 390, 65, 'name', anchor='rt')
            frame.line(d, y+130)
        return image


class BenchTierChart4K:
    def __init__(self, payload):
        order = payload['bench_order']
        self.rows = sorted(order['bench'], key=lambda p:p['bench_order'])
        if [p['bench_order'] for p in self.rows] != [1,2,3,4] or len(order['starting_xi']) != 11:
            raise ValueError('Invalid upstream XI/bench order')
        self.scope = order['scope']

    def render(self, frame, progress=1):
        image, d = frame.base('BENCH PRIORITY', 'Generic one-week squad | Upstream bench order (not personalized)')
        x = frame.x0
        frame.text(d, x+35, 585, 'BENCH', 1000, 50, color='grey_text')
        frame.text(d, x+1390, 585, 'xPts', 250, 50, color='grey_text', anchor='rt')
        frame.text(d, x+1780, 585, 'MIN %', 300, 50, color='grey_text', anchor='rt')
        frame.text(d, x+1850, 585, 'FIXTURES', 900, 50, color='grey_text')
        for i, p in enumerate(self.rows):
            y = 655 + 225*i
            frame.text(d, x+35, y, f"B{p['bench_order']}  {p['player']}", 1050, 84, 'name')
            frame.text(d, x+1390, y, number(p.get('xPts'), 1), 250, 78, 'name', 'cyan', 'rt')
            frame.text(d, x+1780, y+8, number(p.get('minutes_share_pct'), 0, '%'), 300, 68, 'name', anchor='rt')
            fs = p.get('fixtures', [])
            desc = '  |  '.join(f"{f['opponent']} ({f['venue'][0].upper()})" for f in fs) or 'No fixture'
            metrics = '  |  '.join(f"CS {number(None if f.get('clean_sheet_probability') is None else f['clean_sheet_probability']*100, 0, '%')} / FDR {number(f.get('fixture_rating'), 1)}" for f in fs) or 'N/A'
            frame.text(d, x+1850, y, desc, frame.x1-x-1890, 65, 'name')
            frame.text(d, x+35, y+103, metrics, frame.x1-x-70, 54, color='grey_text')
            frame.line(d, y+190)
        return image
