"""Day 2 script-only broadcast shell; original artwork and staged official images."""
import base64
import html
import io
import re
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


@lru_cache(maxsize=4)
def footer_artwork(root):
    """Render the current repository logo in the existing footer's brand slot."""
    from PIL import Image, ImageDraw, ImageOps
    root=Path(root)
    image=artwork(root/'3.png').copy()
    w,h=image.size
    box=(round(.014*w),round(.19*h),round(.174*w),round(.80*h))
    ImageDraw.Draw(image).rectangle(box,fill='#10162a')
    logo=ImageOps.contain(artwork(root/'1.png'),(box[2]-box[0],box[3]-box[1]),Image.Resampling.LANCZOS)
    image.alpha_composite(logo,(box[0]+(box[2]-box[0]-logo.width)//2,box[1]+(box[3]-box[1]-logo.height)//2))
    return image


def branding(root):
    out=io.BytesIO();footer_artwork(root).save(out,format='PNG')
    return {'logo':image_uri(Path(root)/'1.png',trim=True),
            'league':image_uri(Path(root)/'2.png',trim=True),
            'footer':'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()}


def rails(brand, title, gw, position=''):
    return (f'<header class="brand-header"><img class="channel-logo" src="{brand["logo"]}" alt="FPL VORTEX">'
            f'<div><small>{html.escape(position)}{" · " if position else ""}BUY · HOLD · SELL / GW{gw}</small><h1>{html.escape(title)}</h1></div>'
            f'<img class="league-logo" src="{brand["league"]}" alt="Premier League"></header>'
            '<div class="footer-safe-area" aria-hidden="true"></div>')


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
            from day2.script_boards import crest as opponent_crest
            badge = opponent_crest({'assets': assets}, f.get('opponent_club_code'))
            style = fdr_style(f['fdr'])
            fixtures += (f'<div class="fixture" style="background:{style["fill"]};color:{style["foreground"]}">'
                         f'<b>{badge}{html.escape(f["opponent"])} {f["venue"]}</b><span>FDR {style["fdr_text"]}</span>'
                         f'<strong>{f["xpts"]:.1f} xPts</strong></div>')
        if not fixtures:
            fixtures = '<div class="fixture blank"><b>BLANK</b><span>—</span><strong>0.0 xPts</strong></div>'
        weeks += f'<div class="week"><label>GW{w["gw"]}</label>{fixtures}</div>'
    double = any(len(w['fixtures']) > 1 for w in row['weeks'][:5])
    return (f'<aside class="player-panel{" double-week" if double else ""}" data-player-id="{player["id"]}" data-position="{ {1:"GOALKEEPER",2:"DEFENDER",3:"MIDFIELDER",4:"FORWARD"}[row["position"]] }">'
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
h1{font:48px/1 H;text-transform:uppercase;white-space:nowrap}small{font:24px H;color:#f4ce81;letter-spacing:2px}
.footer-safe-area{position:absolute;left:36px;right:36px;top:976px;height:96px;display:flex;align-items:center;justify-content:center}
main{position:absolute;left:55px;right:55px;top:146px;height:690px;display:flex;align-items:center;justify-content:center;gap:30px}
.analysis{flex:1;min-width:0}.with-player{height:780px}.with-player .analysis{align-self:flex-start;height:690px;display:flex;align-items:center;justify-content:center}.player-panel{width:600px;flex:none;height:780px;background:#13263b;
border:2px solid #39566a;border-radius:20px;padding:12px 16px;text-align:center}
.identity{height:410px;position:relative;background:radial-gradient(ellipse,#315574,#112238 70%);border-radius:14px;overflow:hidden}
.portrait{position:absolute;width:calc(100% - 100px);height:330px;bottom:0;left:0;object-fit:contain;object-position:center bottom}
.double-week .identity{height:350px}.double-week .portrait{height:270px}
.crest{position:absolute;top:90px;right:14px;width:80px;height:80px;object-fit:contain;z-index:1}
h2{font:48px/1.1 H;margin:10px 0;white-space:nowrap}.panel-label{font:22px H;color:#f4ce81;margin-bottom:8px}
.five-weeks{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px}.week{min-width:0;display:flex;flex-direction:column;gap:4px}
.week label{font:25px H;color:#CBD5E1}.fixture{border-radius:7px;min-height:95px;padding:6px 2px;display:flex;flex-direction:column;justify-content:center;gap:3px}
.fixture b{font:24px H;white-space:nowrap}.fixture span{font:20px B}.fixture strong{font:24px H}.blank{background:#29394e;color:#d8dee9}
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
.evidence-board,.peer-board{width:100%;background:#f2f6fb;color:#10253a;border-radius:20px;overflow:hidden;padding:18px;box-shadow:0 12px 30px #0004}
.evidence-title{font:32px/1.1 H;background:#13263b;color:#fff;margin:-18px -18px 16px;padding:18px 22px;border-bottom:3px solid #f4ce81}
.evidence-note{font:20px/1.25 B;color:#52647a;text-align:center;padding-top:14px}
.evidence-metric{display:flex;align-items:center;justify-content:space-between;gap:24px;min-height:130px;padding:14px 25px;border-radius:10px;background:#e6edf6;margin:8px 0}
.evidence-metric:nth-child(odd){background:#fff}.evidence-metric span{font:34px H}.evidence-metric b{font:74px H;color:#176681}
.speaking{outline:4px solid #d5a93b;outline-offset:-4px;background-color:#fff2cd!important}
tr.speaking{outline:0}tr.speaking td{box-shadow:inset 0 4px #d5a93b,inset 0 -4px #d5a93b}
.fixture-chart,.recent-chart{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.recent-chart{grid-template-columns:repeat(5,minmax(0,1fr))}
.forecast-column,.recent-column{min-width:0;text-align:center;border-radius:9px;padding:7px 3px;display:flex;flex-direction:column;gap:7px}
.forecast-column>label,.recent-column>label{font:28px H;color:#10253a}.bar-track{height:225px;position:relative;padding-top:44px}.chart-value{position:absolute;top:0;left:0;right:0;font:42px H;color:#10253a}.plot-area{position:absolute;top:44px;bottom:0;left:0;right:0}.zero-line{position:absolute;left:0;right:0;border-top:2px solid #93a4b9;z-index:1}
.forecast-bar{width:100%;position:absolute;min-height:2px;background:linear-gradient(#77d9aa,#27978e);border-radius:8px 8px 0 0;transform-origin:bottom;animation:grow 1s .2s both}
.forecast-bar.negative{background:linear-gradient(#e3627c,#b92b49);transform-origin:top;border-radius:0 0 8px 8px}
.chart-fixture{min-height:94px;display:flex;flex-direction:column;align-items:center;justify-content:center;border-radius:8px;gap:3px;padding:7px 2px}
.chart-fixture b{font:24px H}.chart-fixture span{font:20px H}.chart-blank{background:#d8dee9;color:#10253a}.fixture-crest{height:43px;width:52px;object-fit:contain;align-self:center}
.recent-column .bar-track{height:230px}.recent-column>strong{font:26px H;white-space:nowrap}.recent-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:16px}
.recent-summary>div{background:#e6edf6;border-radius:10px;text-align:center;padding:8px}.recent-summary b{display:block;font:48px H;color:#176681}.recent-summary span{font:22px H}
.compact-board .evidence-metric{min-height:104px}.compact-board .evidence-metric b{font-size:60px}.compact-board .evidence-metric span{font-size:30px}
.forecast-stack{width:100%;display:flex;flex-direction:column;gap:16px}.forecast-summary .evidence-metric{min-height:65px;padding:6px 18px;margin:5px 0}
.forecast-summary .evidence-metric span{font-size:29px}.forecast-summary .evidence-metric b{font-size:46px}.forecast-summary .evidence-note{padding-top:5px;font-size:18px}
.peer-board .evidence-title{font-size:28px;margin-bottom:5px;padding:12px 20px}.peer-table{font-size:26px;border-spacing:2px;table-layout:auto}
.peer-table th{font:22px H;color:#52647a;padding:3px}.peer-table td{background:#e6edf6;color:#10253a;padding:4px 9px;border-radius:3px}.peer-table td:first-child{text-align:left}
.peer-table .selected-player td{background:#fff0bd;color:#10253a}.peer-table th:first-child{width:45%}
@keyframes grow{from{transform:scaleY(0)}}
.decision,.together{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:90px;font:260px/1 H;animation:decision-pop 1s both}
.together{font-size:175px;animation:pop .38s both}
@keyframes decision-pop{0%,100%{opacity:0;transform:scale(.65)}22%{opacity:1;transform:scale(1.08)}35%,80%{opacity:1;transform:scale(1)}}
.decisions td{font:48px/1.08 H}.decisions th{font:58px H}
.decisions th:first-child{color:#43ed94}.decisions th:last-child{color:#ff5366}.decisions th:nth-child(2){color:#ffda44}
.fdr-table th,.fdr-table td{font:34px/1.07 H;padding:7px 3px}
.fdr-table th:first-child{width:330px}.fdr-table th:nth-last-child(2){width:100px}
.fdr-table td div{display:flex;align-items:center;justify-content:center;gap:5px}
.fdr-table .fixture-crest{width:34px;height:34px;flex:none}
.fixture .fixture-crest{height:23px;width:23px;vertical-align:middle;margin-right:3px}
.with-player .peer-table,.with-player .peer-table th{font:31px/1 H}
@keyframes in{from{opacity:0;transform:translateX(-40px)}}@keyframes pop{from{opacity:0;transform:scale(.9)}}
'''


def page(title, content, caption, fonts, brand, gw, panel=''):
    font_css = ''.join(f'@font-face{{font-family:{name};src:url(data:font/ttf;base64,{font})}}'
                       for name, font in zip(('H', 'B'), fonts))
    match = re.search(r'data-position="([^"]+)"', panel)
    position = match[1] if match else ''
    return (f'<!doctype html><html><meta charset="utf-8"><style>{font_css}{CSS}</style><body>'
            f'{rails(brand, title, gw, position)}<main class="{"with-player" if panel else ""}">'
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
      for (const element of document.querySelectorAll('.analysis, .player-panel, .five-weeks, .evidence-board, .forecast-stack, h1, h2')) {
        const r = element.getBoundingClientRect();
        if (r.x < 0 || r.right > 1921 || r.y < 0 || r.bottom > 975 ||
            element.scrollWidth > element.clientWidth + 2) failures.push(element.className || element.tagName);
        if ((element.matches('.analysis') && (r.y < main.y - 1 || r.bottom > main.bottom + 1)) ||
            (element.matches('.analysis,.player-panel') && element.scrollHeight > element.clientHeight + 2)) failures.push('content-height');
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
        im = artwork(Path(root)/filename).copy()
        im.thumbnail((x(box[2]-box[0]),y(box[3]-box[1])), Image.Resampling.LANCZOS)
        canvas.paste(im,(x((box[0]+box[2])/2)-im.width//2,y((box[1]+box[3])/2)-im.height//2),im)
    asset('1.png',(64,24,364,116)); asset('2.png',(1616,24,1856,116))
    label = f'{title} · GW{gw}'
    size=52
    while draw.textlength(label, font=ImageFont.truetype(str(font), y(size))) > x(1150):
        size-=1
    draw.text((x(990),y(72)),label,font=ImageFont.truetype(str(font),y(size)),fill='white',anchor='mm')
    content=image.crop((x(40),y(86),x(1880),y(985)))
    fitted=ImageOps.contain(content,(x(1830),y(800)),Image.Resampling.LANCZOS)
    canvas.paste(fitted,((w-fitted.width)//2,y(156)))
    return canvas
