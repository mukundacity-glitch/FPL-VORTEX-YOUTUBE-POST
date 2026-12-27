"""Day 2 script-only broadcast shell; original artwork and staged official images."""
import base64
import html
import io
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=16)
def artwork(path):
    from PIL import Image
    with Image.open(path) as source:
        image = source.convert('RGBA')
    bounds = image.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
    if not bounds:
        raise ValueError('Empty approved branding artwork')
    return image.crop(bounds)


@lru_cache(maxsize=64)
def image_uri(path, *, trim=False):
    from PIL import Image
    with Image.open(path) as source:
        image = source.convert('RGBA')
    if trim:
        image = artwork(path)
    out = io.BytesIO()
    image.save(out, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()


def branding(root):
    return {key: image_uri(Path(root) / filename, trim=True)
            for key, filename in (('logo', '1.png'), ('league', '2.png'), ('footer', '3.png'))}


def rails(brand, title, gw):
    return (f'<header class="brand-header"><img class="channel-logo" src="{brand["logo"]}" alt="FPL VORTEX">'
            f'<div><small>BUY · HOLD · SELL / GW{gw}</small><h1>{html.escape(title)}</h1></div>'
            f'<img class="league-logo" src="{brand["league"]}" alt="Premier League"></header>'
            f'<footer class="brand-footer"><img src="{brand["footer"]}" '
            'alt="YouTube @FPLVORTEX; X @FPLVORTEXM; Telegram t.me/FPLVortexDailyBot; Instagram @fplvortex"></footer>')


def player_panel(player, row, assets):
    from day2.script_narration import player_name
    from video_studio.production_preflight import checked_asset
    from video_studio.next6_xpts import fdr_style
    asset = assets['players'][player['id']]
    if (asset['player_id'], asset['player_code'], asset['team_id'], asset['club_code']) != (
            row['player_id'], row['player_code'], row['team_id'], row['club_code']):
        raise ValueError('Persistent player panel identity mismatch')
    portrait = image_uri(checked_asset(asset['portrait']), trim=True)
    crest = image_uri(checked_asset(asset['crest']))
    weeks = ''
    for w in row['weeks'][:5]:
        fixtures = ''
        for f in w['fixtures']:
            style = fdr_style(f['fdr'])
            fixtures += (f'<div class="fixture" style="background:{style["fill"]};color:{style["foreground"]}">'
                         f'<b>{html.escape(f["opponent"])} {f["venue"]}</b><span>FDR {style["fdr_text"]}</span>'
                         f'<strong>{f["xpts"]:.1f} xPts</strong></div>')
        if not fixtures:
            fixtures = '<div class="fixture blank"><b>BLANK</b><span>—</span><strong>0.0 xPts</strong></div>'
        weeks += f'<div class="week"><label>GW{w["gw"]}</label>{fixtures}</div>'
    double = any(len(w['fixtures']) > 1 for w in row['weeks'][:5])
    return (f'<aside class="player-panel{" double-week" if double else ""}" data-player-id="{player["id"]}">'
            f'<div class="identity"><img class="crest" src="{crest}" alt="Club crest">'
            f'<img class="portrait" src="{portrait}" alt="{html.escape(player_name(player), quote=True)}"></div>'
            f'<h2>{html.escape(player_name(player))}</h2><div class="panel-label">NEXT FIVE GAMEWEEKS · ESTIMATES</div>'
            f'<div class="five-weeks">{weeks}</div><div class="panel-key">H = home · A = away · lower FDR = easier</div></aside>')


CSS = '''
*{margin:0;box-sizing:border-box}body{width:1920px;height:1080px;overflow:hidden;color:#fff;font-family:B;
background:radial-gradient(circle at 15% 0,#14305f,#070D1F 65%)}
.brand-header{position:absolute;top:16px;left:40px;right:40px;height:112px;display:grid;
grid-template-columns:300px minmax(0,1fr) 240px;align-items:center;gap:28px;padding:12px 24px;
background:linear-gradient(110deg,#11283a,#0c1c2d,#172e40);border:2px solid #39566a;border-bottom:3px solid #f4ce81;border-radius:14px}
.channel-logo,.league-logo{width:100%;height:84px;object-fit:contain}.brand-header div{text-align:center;min-width:0}
h1{font:52px/1 H;text-transform:uppercase;white-space:nowrap}small{font:24px H;color:#f4ce81;letter-spacing:2px}
.brand-footer{position:absolute;left:36px;right:36px;top:928px;height:148px;display:flex;align-items:center;justify-content:center}
.brand-footer img{width:100%;height:100%;object-fit:contain}
main{position:absolute;left:55px;right:55px;top:146px;height:690px;display:flex;align-items:center;justify-content:center;gap:30px}
.analysis{flex:1;min-width:0}.with-player{height:780px}.with-player .analysis{align-self:flex-start;height:690px;display:flex;align-items:center;justify-content:center}.player-panel{width:600px;flex:none;height:780px;background:#13263b;
border:2px solid #39566a;border-radius:20px;padding:12px 16px;text-align:center}
.identity{height:410px;position:relative;background:radial-gradient(ellipse,#315574,#112238 70%);border-radius:14px;overflow:hidden}
.portrait{position:absolute;width:100%;height:330px;bottom:0;left:0;object-fit:contain;object-position:center bottom}
.double-week .identity{height:350px}.double-week .portrait{height:270px}
.crest{position:absolute;top:4px;left:calc(50% - 37px);width:74px;height:74px;object-fit:contain;z-index:1}
h2{font:44px/1.1 H;margin:10px 0;white-space:nowrap}.panel-label{font:21px H;color:#f4ce81;margin-bottom:8px}
.five-weeks{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px}.week{min-width:0;display:flex;flex-direction:column;gap:4px}
.week label{font:23px H;color:#CBD5E1}.fixture{border-radius:7px;min-height:95px;padding:6px 2px;display:flex;flex-direction:column;justify-content:center;gap:3px}
.fixture b{font:22px H;white-space:nowrap}.fixture span{font:18px B}.fixture strong{font:21px H}.blank{background:#29394e;color:#d8dee9}
.panel-key{font:18px B;color:#CBD5E1;margin-top:8px}.caption{position:absolute;left:65px;right:65px;top:845px;height:77px;
font:27px/1.25 B;color:#CBD5E1;text-align:center;display:flex;align-items:center;justify-content:center}
.caption--player{right:690px;font-size:25px}
table{width:100%;border-collapse:separate;border-spacing:5px;font-size:29px;text-align:center;table-layout:fixed}
th{font:27px H;color:#F5C542;padding:6px}td{background:#0B1B3A;padding:12px 5px;border-radius:8px;overflow-wrap:anywhere}
.with-player table{font-size:25px}.with-player th{font-size:24px}.dense{font-size:21px;border-spacing:3px}.dense td{padding:2px}.dense th{font-size:24px}
.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;width:100%}.tile{background:#0B1B3A;border-radius:22px;border-top:5px solid #F5C542;
padding:35px 12px;text-align:center;animation:pop .6s both}.tile b{display:block;font:80px H;color:#77D9AA}.tile span{font-size:29px;color:#CBD5E1}
.big{font:84px/1.1 H;text-align:center;text-transform:uppercase;animation:pop .7s both}
tr{animation:in .45s both}.fdr-guide{font:24px B;color:#CBD5E1;text-align:center;margin-top:20px}
.fdr-table th:first-child{width:250px}.fdr-table th:last-child{width:310px}.fdr-table td{font-size:27px}
@keyframes in{from{opacity:0;transform:translateX(-40px)}}@keyframes pop{from{opacity:0;transform:scale(.9)}}
'''


def page(title, content, caption, fonts, brand, gw, panel=''):
    font_css = ''.join(f'@font-face{{font-family:{name};src:url(data:font/ttf;base64,{font})}}'
                       for name, font in zip(('H', 'B'), fonts))
    return (f'<!doctype html><html><meta charset="utf-8"><style>{font_css}{CSS}</style><body>'
            f'{rails(brand, title, gw)}<main class="{"with-player" if panel else ""}">'
            f'<section class="analysis">{content}</section>{panel}</main>'
            f'<div class="caption{" caption--player" if panel else ""}">{html.escape(caption)}</div></body></html>')


def check_layout(tab):
    """Fit names, then reject clipped analysis or failed images before encoding."""
    tab.evaluate('''() => {
      for (const element of document.querySelectorAll('h1,h2')) {
        let size = parseFloat(getComputedStyle(element).fontSize);
        while (element.scrollWidth > element.clientWidth && size > 26) element.style.fontSize = `${--size}px`;
      }
    }''')
    failures = tab.evaluate('''() => {
      const failures = [];
      for (const image of document.images) if (!image.complete || !image.naturalWidth) failures.push('image');
      const main = document.querySelector('main').getBoundingClientRect();
      for (const element of document.querySelectorAll('.analysis, .player-panel, .five-weeks, h1, h2')) {
        const r = element.getBoundingClientRect();
        if (r.x < 0 || r.right > 1921 || r.y < 0 || r.bottom > 975 ||
            element.scrollWidth > element.clientWidth + 2) failures.push(element.className || element.tagName);
        if ((element.matches('.analysis') && (r.y < main.y - 1 || r.bottom > main.bottom + 1)) ||
            (element.matches('.player-panel') && element.scrollHeight > element.clientHeight + 2)) failures.push('content-height');
      }
      return failures;
    }''')
    if failures:
        raise ValueError('Day 2 slide layout failed: ' + ', '.join(sorted(set(failures))))


def brand_card(image, root, title, gw, font):
    """Compose existing card within the same safe rails as the HTML scenes."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    w, h = image.size
    canvas = Image.new('RGB', (w, h), '#070D1F')
    x, y = lambda v: round(v * w / 1920), lambda v: round(v * h / 1080)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x(40), y(16), x(1880), y(128)), radius=y(14), fill='#11283a', outline='#f4ce81', width=max(1,y(2)))
    def asset(filename, box):
        im = artwork(Path(root) / filename).copy()
        im.thumbnail((x(box[2]-box[0]),y(box[3]-box[1])), Image.Resampling.LANCZOS)
        canvas.paste(im,(x((box[0]+box[2])/2)-im.width//2,y((box[1]+box[3])/2)-im.height//2),im)
    asset('1.png',(64,24,364,116)); asset('2.png',(1616,24,1856,116)); asset('3.png',(36,928,1884,1076))
    label = f'{title} · GW{gw}'
    size=52
    while draw.textlength(label, font=ImageFont.truetype(str(font), y(size))) > x(1150):
        size-=1
    draw.text((x(990),y(72)),label,font=ImageFont.truetype(str(font),y(size)),fill='white',anchor='mm')
    content=image.crop((x(40),y(86),x(1880),y(985)))
    fitted=ImageOps.contain(content,(x(1830),y(750)),Image.Resampling.LANCZOS)
    canvas.paste(fitted,((w-fitted.width)//2,y(156)))
    return canvas
