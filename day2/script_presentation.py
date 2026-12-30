"""Day 2 script-only broadcast shell; original artwork and staged official images."""
import base64
import html
import io
import re
from functools import lru_cache
from pathlib import Path
from day2.script_theme import INK, VIOLET, gradient_background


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


def rails(brand, title, gw, position='', chapter='intro'):
    chapter_label = {'buy':'BUY TARGETS','sell':'SELL ALERTS','hold':'HOLD WATCH','closing':'FINAL VERDICT','intro':'BUY · HOLD · SELL'}[chapter]
    return (f'<header class="brand-header"><img class="channel-logo" src="{brand["logo"]}" alt="FPL VORTEX">'
            f'<div><small>{html.escape(position)}{" · " if position else ""}<span class="chapter-label">{chapter_label}</span> / GW{gw}</small><h1>{html.escape(title)}</h1></div>'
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
            style = fdr_style(f['fdr'])
            opponent_record=assets.get('crests',{}).get(f.get('opponent_club_code'))
            opponent=(f'<img class="opponent-crest" src="{image_uri(checked_asset(opponent_record))}" alt="">'
                      if opponent_record else '')
            fixtures += (f'<div class="fixture" style="background:{style["fill"]};color:{style["foreground"]}">'
                         f'<b>{opponent}{html.escape(f["opponent"])} {f["venue"]}</b><span>FDR {style["fdr_text"]}</span>'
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
*{margin:0;box-sizing:border-box}body{width:1920px;height:1080px;overflow:hidden;color:#37003C;font-family:B;
background:linear-gradient(132deg,#00F578 0%,#00E7AE 47%,#00DDEB 100%)}
.brand-header{position:absolute;top:16px;left:40px;right:40px;height:112px;display:grid;
grid-template-columns:300px minmax(0,1fr) 240px;align-items:center;gap:28px;padding:12px 24px;
background:linear-gradient(110deg,#00F578,#00E6B3,#00DDEB);border:2px solid #B9E9DC;border-bottom:3px solid #9636F2;border-radius:14px}
.channel-logo,.league-logo{width:100%;height:84px;object-fit:contain}.brand-header div{text-align:center;min-width:0}
h1{font:48px/1 H;text-transform:uppercase;white-space:nowrap}small{font:24px H;color:#9636F2;letter-spacing:2px}
.footer-safe-area{position:absolute;left:36px;right:36px;top:976px;height:96px;display:flex;align-items:center;justify-content:center}
main{position:absolute;left:55px;right:55px;top:146px;height:690px;display:flex;align-items:center;justify-content:center;gap:30px}
.analysis{flex:1;min-width:0}.with-player{height:780px}.with-player .analysis{align-self:flex-start;height:690px;display:flex;align-items:center;justify-content:center}.player-panel{width:600px;flex:none;height:780px;background:#F7F8FC;
border:2px solid #B9E9DC;border-radius:20px;padding:12px 16px;text-align:center}
.identity{height:410px;position:relative;background:radial-gradient(ellipse,#00EAB0,#0CDCED 70%);border-radius:14px;overflow:hidden}
.portrait{position:absolute;width:calc(100% - 100px);height:330px;bottom:0;left:0;object-fit:contain;object-position:center bottom}
.double-week .identity{height:350px}.double-week .portrait{height:270px}
.crest{position:absolute;top:90px;right:14px;width:80px;height:80px;object-fit:contain;z-index:1}
h2{font:48px/1.1 H;margin:10px 0;white-space:nowrap}.panel-label{font:22px H;color:#9636F2;margin-bottom:8px}
.five-weeks{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px}.week{min-width:0;display:flex;flex-direction:column;gap:4px}
.week label{font:25px H;color:#4E3150}.fixture{border-radius:7px;min-height:95px;padding:6px 2px;display:flex;flex-direction:column;justify-content:center;gap:3px}
.fixture b{font:24px H;white-space:nowrap}.fixture span{font:20px B}.fixture strong{font:24px H}.blank{background:#EEE8F4;color:#4E3150}
.panel-key{font:18px B;color:#4E3150;margin-top:8px}.caption{position:absolute;left:65px;right:65px;top:845px;height:77px;
font:27px/1.25 B;color:#4E3150;text-align:center;display:flex;align-items:center;justify-content:center}
.caption--player{right:690px;font-size:25px}
table{width:100%;border-collapse:separate;border-spacing:5px;font-size:29px;text-align:center;table-layout:fixed}
th{font:27px H;color:#7909C5;padding:6px}td{background:#FFFFFF;padding:12px 5px;border-radius:8px;overflow-wrap:anywhere}
.with-player table{font-size:25px}.with-player th{font-size:24px}.dense{font-size:21px;border-spacing:3px}.dense td{padding:2px}.dense th{font-size:24px}
.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;width:100%}.tile{background:#FFFFFF;border-radius:22px;border-top:5px solid #7909C5;
padding:35px 12px;text-align:center;animation:pop .6s both}.tile b{display:block;font:80px H;color:#007D5A}.tile span{font-size:29px;color:#4E3150}
.big{font:84px/1.1 H;text-align:center;text-transform:uppercase;animation:pop .7s both}
tr{animation:in .45s both}.fdr-guide{font:24px B;color:#4E3150;text-align:center;margin-top:20px}
.fdr-table th:first-child{width:250px}.fdr-table th:last-child{width:310px}.fdr-table td{font-size:27px}
.evidence-board,.peer-board{width:100%;background:#FFFFFF;color:#37003C;border-radius:20px;overflow:hidden;padding:18px;box-shadow:0 12px 30px #0004}
.evidence-title{font:32px/1.1 H;background:#F7F8FC;color:#37003C;margin:-18px -18px 16px;padding:18px 22px;border-bottom:3px solid #9636F2}
.evidence-note{font:20px/1.25 B;color:#5F4B63;text-align:center;padding-top:14px}
.evidence-metric{display:flex;align-items:center;justify-content:space-between;gap:24px;min-height:130px;padding:14px 25px;border-radius:10px;background:#E7F9F3;margin:8px 0}
.evidence-metric:nth-child(odd){background:#fff}.evidence-metric span{font:34px H}.evidence-metric b{font:74px H;color:#007D5A}
.speaking{outline:4px solid #9636F2;outline-offset:-4px;background-color:#EDE0FF!important}
tr.speaking{outline:0}tr.speaking td{box-shadow:inset 0 4px #9636F2,inset 0 -4px #9636F2}
.fixture-chart,.recent-chart{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.recent-chart{grid-template-columns:repeat(5,minmax(0,1fr))}
.forecast-column,.recent-column{min-width:0;text-align:center;border-radius:9px;padding:7px 3px;display:flex;flex-direction:column;gap:7px}
.forecast-column>label,.recent-column>label{font:28px H;color:#37003C}.bar-track{height:225px;position:relative;padding-top:44px}.chart-value{position:absolute;top:0;left:0;right:0;font:42px H;color:#37003C}.plot-area{position:absolute;top:44px;bottom:0;left:0;right:0}.zero-line{position:absolute;left:0;right:0;border-top:2px solid #93a4b9;z-index:1}
.forecast-bar{width:100%;position:absolute;min-height:2px;background:linear-gradient(#77d9aa,#00A978);border-radius:8px 8px 0 0;transform-origin:bottom;animation:grow .65s .12s cubic-bezier(.22,.8,.22,1) both}
.forecast-bar.negative{background:linear-gradient(#e3627c,#b92b49);transform-origin:top;border-radius:0 0 8px 8px}
.chart-fixture{min-height:94px;display:flex;flex-direction:column;align-items:center;justify-content:center;border-radius:8px;gap:3px;padding:7px 2px}
.chart-fixture b{font:24px H}.chart-fixture span{font:20px H}.chart-blank{background:#EEE8F4;color:#37003C}.fixture-crest{height:43px;width:52px;object-fit:contain;align-self:center}
.recent-column .bar-track{height:230px}.recent-column>strong{font:26px H;white-space:nowrap}.recent-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:16px}
.recent-summary>div{background:#E7F9F3;border-radius:10px;text-align:center;padding:8px}.recent-summary b{display:block;font:48px H;color:#007D5A}.recent-summary span{font:22px H}
.compact-board .evidence-metric{min-height:104px}.compact-board .evidence-metric b{font-size:60px}.compact-board .evidence-metric span{font-size:30px}
.forecast-stack{width:100%;display:flex;flex-direction:column;gap:16px}.forecast-summary .evidence-metric{min-height:65px;padding:6px 18px;margin:5px 0}
.forecast-summary .evidence-metric span{font-size:29px}.forecast-summary .evidence-metric b{font-size:46px}.forecast-summary .evidence-note{padding-top:5px;font-size:18px}
.peer-board .evidence-title{font-size:28px;margin-bottom:5px;padding:12px 20px}.peer-table{font-size:26px;border-spacing:2px;table-layout:auto}
.peer-table th{font:22px H;color:#5F4B63;padding:3px}.peer-table td{background:#E7F9F3;color:#37003C;padding:4px 9px;border-radius:3px}.peer-table td:first-child{text-align:left}
.peer-table .selected-player td{background:#E5D6FF;color:#37003C}.peer-table th:first-child{width:45%}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes in{from{opacity:0;transform:translateX(-40px)}}@keyframes pop{from{opacity:0;transform:scale(.9)}}

body{--accent:#7909C5;--chapter-surface:#EDE0FF;--positive:#007D5A;font-variant-numeric:tabular-nums}
body[data-chapter=buy]{--accent:#006A4B;--chapter-surface:#D9FBEA}
body[data-chapter=sell]{--accent:#B92B49;--chapter-surface:#FFE5EB}
body[data-chapter=hold]{--accent:#815000;--chapter-surface:#FFF2D1}
body:before{content:"";position:absolute;inset:0;pointer-events:none;background:
  radial-gradient(ellipse at 92% 0%,#9636F250 0%,transparent 37%),
  repeating-linear-gradient(132deg,transparent 0 285px,#9636F217 285px 294px,transparent 294px 320px)}
.brand-header{background:linear-gradient(108deg,#00F578,#00E8AE,#00DDEB);border:2px solid #FFFFFF90;border-radius:22px;border-bottom:4px solid var(--accent);box-shadow:0 8px 24px #37003C20}
.channel-logo,.league-logo{height:92px;background:transparent;border:0;border-radius:0;padding:0;object-fit:contain;filter:none}
.brand-header small{color:#37003C;letter-spacing:2px;font-size:23px}
.player-panel{background:#FFFFFF;border:2px solid #FFFFFF;border-top:6px solid var(--accent);box-shadow:0 10px 24px #37003C20}
.identity{background:linear-gradient(138deg,#00F578,#00DDEB);border-radius:16px}
.crest{background:white;border-radius:16px;padding:7px}
.panel-label{color:var(--accent)}.panel-key,.week label{color:#4E3150}
.evidence-board,.peer-board{border:1px solid #FFFFFF;box-shadow:0 10px 24px #37003C20}
.evidence-title{background:#37003C;color:#FFF;border-bottom:4px solid var(--accent);letter-spacing:.35px}
.evidence-metric b,.recent-summary b{color:#007D5A}
.evidence-metric{animation:reveal .48s cubic-bezier(.22,.8,.22,1) both}
.evidence-metric:nth-of-type(2){animation-delay:.08s}
.evidence-metric:nth-of-type(3){animation-delay:.16s}
.evidence-metric:nth-of-type(4){animation-delay:.24s}
.forecast-column:nth-child(2) .forecast-bar,.recent-column:nth-child(2) .forecast-bar{animation-delay:.23s}
.forecast-column:nth-child(3) .forecast-bar,.recent-column:nth-child(3) .forecast-bar{animation-delay:.34s}
.forecast-column:nth-child(4) .forecast-bar,.recent-column:nth-child(4) .forecast-bar{animation-delay:.45s}
.forecast-column:nth-child(5) .forecast-bar,.recent-column:nth-child(5) .forecast-bar{animation-delay:.56s}
.forecast-column:nth-child(6) .forecast-bar{animation-delay:.67s}
.chart-value{animation:reveal .45s .45s both}
.speaking{outline:4px solid var(--accent);outline-offset:-4px;background-color:var(--chapter-surface)!important}
tr.speaking td{box-shadow:inset 0 4px var(--accent),inset 0 -4px var(--accent)}
.tile{background:white;border-top:6px solid var(--accent)}
.big{color:var(--accent);background:#FFFFFFEF;border-radius:26px;padding:58px 42px;box-shadow:0 10px 24px #37003C20}
.caption{background:#FFFFFFED;border-radius:12px;padding:8px 18px;color:#37003C}
th{color:#37003C}.decision-board th{padding:14px;font-size:34px;border-radius:10px;color:white}.decision-board th:nth-child(1){background:#006A4B}.decision-board th:nth-child(2){background:#B92B49}.decision-board th:nth-child(3){background:#815000}.decision-board td{padding:22px 10px;font-size:36px}.fdr-guide{color:#37003C}
.peer-table .selected-player td{background:var(--chapter-surface);color:#37003C}
@keyframes reveal{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}

body{--chapter-text:#F6F8FD}
body[data-chapter=buy]{--chapter-text:#00F578}
body[data-chapter=sell]{--chapter-text:#FF5252}
body[data-chapter=hold]{--chapter-text:#FFD83D}
.chapter-label{display:inline-block;background:#37003C;color:var(--chapter-text);padding:4px 12px;border-radius:7px;letter-spacing:1px}
.big.verdict{background:#37003C;color:#FFFFFF;font-size:90px}
.verdict-label{display:block;color:var(--chapter-text);font-size:112px;line-height:1.08}
.verdict-name{display:block;color:#FFFFFF;font-size:70px;line-height:1.1;margin-top:16px}
.decision-board th:nth-child(1),.decision-board th:nth-child(2),.decision-board th:nth-child(3){background:#37003C;border-bottom:5px solid currentColor}
.decision-board th:nth-child(1){color:#00F578}
.decision-board th:nth-child(2){color:#FF5252}
.decision-board th:nth-child(3){color:#FFD83D}
.evidence-title{font-size:38px;line-height:1.1}
.evidence-metric span{font-size:43px}
.evidence-metric b{font-size:84px}
.evidence-note{font-size:23px}
.forecast-column>label,.recent-column>label{font-size:32px}
.chart-value{font-size:46px}
.chart-fixture b{font-size:27px}
.chart-fixture span{font-size:22px;line-height:1.05;white-space:nowrap}
.chart-fixture{min-height:138px;gap:3px;padding:5px 2px}
.double-fixture-chart .bar-track{height:176px}
.double-fixture-chart .chart-fixture{min-height:116px;gap:2px;padding:3px 2px}
.double-fixture-chart .fixture-crest{height:32px}
.double-fixture-chart .chart-fixture b{font-size:25px}
.double-fixture-chart .chart-fixture span{font-size:21px}
.recent-column>strong{font-size:28px}
.recent-summary b{font-size:52px}
.recent-summary span{font-size:24px}
.compact-board .evidence-metric span{font-size:35px}
.compact-board .evidence-metric b{font-size:65px}
.forecast-summary .evidence-metric span{font-size:34px}
.forecast-summary .evidence-metric b{font-size:52px}
.forecast-summary .evidence-note{font-size:20px}
.peer-board .evidence-title{font-size:32px}
.peer-table{font-size:28px}
.peer-table th{font-size:25px}
.fdr-table td{font-size:29px}
.fdr-table th{font-size:29px}
.fdr-guide{font-size:26px}

/* Larger broadcast text, with an expanded fixture column and protected caption lane. */
h1{font-size:52px}
.brand-header small{font-size:24px}
.player-panel{width:645px;padding-left:14px;padding-right:14px}
.caption--player{right:735px;font-size:28px}
.player-panel .panel-label{font-size:25px}
.five-weeks{gap:4px}
.week label{font-size:29px}
.fixture{min-height:100px;padding:5px 2px;gap:2px}
.fixture b{font-size:28px;line-height:1.1}
.fixture span{font-size:26px;line-height:1.1;white-space:nowrap}
.fixture strong{font-size:27px;line-height:1.1;white-space:nowrap}
.panel-key{font-size:22px}
.evidence-title{font-size:44px;line-height:1}
.evidence-metric span{font-size:50px;line-height:1.08}
.evidence-metric b{font-size:85px}
.evidence-note{font-size:26px;line-height:1.15}
.forecast-column>label,.recent-column>label{font-size:36px}
.chart-value{font-size:50px}
.bar-track{padding-top:54px}
.plot-area{top:54px}
.chart-fixture b{font-size:29px}
.chart-fixture span{font-size:25px;line-height:1.05}
.double-fixture-chart .chart-fixture b{font-size:27px}
.double-fixture-chart .chart-fixture span{font-size:24px}
.recent-column>strong{font-size:29px}
.recent-summary span{font-size:28px}
.compact-board .evidence-metric span{font-size:40px}
.forecast-summary .evidence-metric span{font-size:40px}
.forecast-summary .evidence-metric b{font-size:56px}
.forecast-summary .evidence-note{font-size:23px}
.peer-board .evidence-title{font-size:35px}
.peer-table{font-size:30px}
.peer-table th{font-size:27px}
.fdr-table td{font-size:31px}
.fdr-table th{font-size:32px}
.fdr-guide{font-size:29px}

/* The real forecast scene includes up to five comparison players. Keep the
   three headline metrics prominent in a compact row, leaving room for names. */
.forecast-stack{gap:12px;flex:none}
.forecast-stack .forecast-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;padding:14px}
.forecast-stack .forecast-summary .evidence-title{grid-column:1/-1;margin:-14px -14px 2px;padding:14px 18px}
.forecast-stack .forecast-summary .evidence-metric{min-width:0;min-height:128px;flex-direction:column;align-items:center;justify-content:center;gap:6px;margin:0;padding:8px;text-align:center;background:#E7F9F3}
.forecast-stack .forecast-summary .evidence-metric span{font-size:32px;line-height:1.1;overflow-wrap:anywhere}
.forecast-stack .forecast-summary .evidence-metric b{font-size:56px;line-height:1.05}
.forecast-stack .forecast-summary .evidence-note{grid-column:1/-1;padding:3px 0 0}
.forecast-stack .peer-board{padding:14px}
.forecast-stack .peer-board .evidence-title{margin:-14px -14px 4px;padding:12px 16px;font-size:32px}
.forecast-stack .peer-table{table-layout:fixed}
.forecast-stack .peer-table td{line-height:1.12;padding:5px 8px}
.forecast-stack .peer-table td:first-child{overflow-wrap:anywhere}
.forecast-stack.compact-peers .peer-table td{font-size:27px;padding:3px 7px}
.forecast-stack.compact-peers .peer-table th:first-child{width:53%}
.forecast-stack.compact-peers .peer-table th:not(:first-child){font-size:24px}
.forecast-stack.compact-peers .peer-board .evidence-title{padding:10px 14px}
.forecast-stack.compact-peers .forecast-summary .evidence-metric{min-height:108px;padding:5px;gap:4px}
.forecast-stack.compact-peers .forecast-summary .evidence-title{padding:10px 18px}
.caption{padding:3px 18px}

/* Day 2 review refinements: actual native 16:9 canvas, expanded content,
   exactly one player identity panel, and semantic category contrast. */
.brand-header{left:24px;right:24px;top:12px;border-radius:18px}
main{left:24px;right:24px;gap:20px}
.caption{left:24px;right:24px}.caption--player{right:704px}
body[data-chapter=buy] .brand-header h1,body[data-chapter=hold] .brand-header h1,body[data-chapter=sell] .brand-header h1{
  color:var(--chapter-text);background:#37003C;border-radius:9px;padding:4px 10px;font-size:48px
}
body[data-chapter=buy] .evidence-title,body[data-chapter=hold] .evidence-title,body[data-chapter=sell] .evidence-title{color:var(--chapter-text)}
.identity{height:410px}
.portrait{height:388px;width:calc(100% - 136px)}
.crest{width:116px;height:116px;top:38px;right:12px;padding:8px}
.double-week .identity{height:350px}.double-week .portrait{height:328px}
.fixture b{display:flex;align-items:center;justify-content:center;font-size:24px;gap:3px}
.opponent-crest{width:28px;height:28px;object-fit:contain;flex:none;background:#fff;border-radius:5px;padding:2px}
.fixture-crest{height:52px;width:62px}
.fdr-table .fixture-crest{height:48px;width:48px;display:inline-block;vertical-align:middle;margin-right:6px}
.fdr-table td:first-child{text-align:left;padding:6px 4px}
.fdr-table td:first-child img{max-width:48px}
.forecast-bar[data-band=high],.bar-key i[data-band=high]{background:#007D5A}
.forecast-bar[data-band=mid],.bar-key i[data-band=mid]{background:#D28B05}
.forecast-bar[data-band=low],.bar-key i[data-band=low]{background:#B92B49}
.forecast-bar[data-band=level],.bar-key i[data-band=level]{background:#5475DB}
.bar-key{font:20px H;white-space:nowrap}
.bar-key i{width:16px;height:16px;display:inline-block;border-radius:3px;vertical-align:middle;margin:0 2px 2px 6px}
.bar-track{height:211px}
.recent-column .bar-track{height:205px}
.double-fixture-chart .bar-track{height:164px}
.double-fixture-chart .fixture-crest{height:38px;width:48px}
.recent-summary{margin-top:12px}
.recent-summary span{font-size:26px}
.chapter-board{width:100%;display:flex;flex-direction:column;gap:12px}
.chapter-group{--group-colour:#00F578;--group-surface:#E5FAF3;border-radius:17px;background:white;padding:10px;border-top:5px solid var(--group-colour)}
.chapter-group[data-category=hold]{--group-colour:#FFD83D;--group-surface:#FFF5D1}
.chapter-group[data-category=sell]{--group-colour:#FF5252;--group-surface:#FFE7ED}
.chapter-group-title{background:#37003C;color:var(--group-colour);border-radius:10px;text-align:center;padding:9px 12px;font:42px H;margin-bottom:10px}
.chapter-cards{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}
.chapter-group[data-count="1"] .chapter-cards{grid-template-columns:minmax(0,1fr)}
.chapter-group[data-count="2"] .chapter-cards{grid-template-columns:repeat(2,minmax(0,1fr))}
.chapter-group[data-count="3"] .chapter-cards{grid-template-columns:repeat(3,minmax(0,1fr))}
.chapter-group[data-count="4"] .chapter-cards{grid-template-columns:repeat(4,minmax(0,1fr))}
.chapter-player{min-width:0;background:var(--group-surface);padding:9px;border-radius:13px;border:1px solid #37003c25;animation:reveal .5s both}
.chapter-photo{height:290px;position:relative;background:linear-gradient(140deg,#00E7A8,#00DDEB);border-radius:10px;overflow:hidden}
.chapter-portrait{position:absolute;left:0;bottom:0;width:100%;height:100%;object-fit:contain;object-position:center bottom}
.chapter-crest{position:absolute;top:9px;right:9px;width:85px;height:85px;object-fit:contain;background:white;padding:5px;border-radius:12px}
.chapter-details{min-width:0;padding:8px 2px;text-align:center}
.chapter-name{display:block;font:31px/1.08 H;overflow-wrap:normal;word-break:normal}
.chapter-details small{font:21px H;letter-spacing:0;color:#4E3150}
.chapter-projections{display:grid;grid-template-columns:1fr 1fr;gap:5px;margin-top:8px}
.chapter-projections span{border-radius:9px;background:#FFFFFF;color:#37003C;padding:8px 2px;font:18px/1.1 H}
.chapter-projections b{display:block;font:40px/1.1 H;color:#007D5A}
.chapter-group[data-count="1"] .chapter-player{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:22px}
.chapter-group[data-count="1"] .chapter-photo{height:365px}
.chapter-note{text-align:center;color:#37003C;font:24px H;background:#FFFFFFD9;border-radius:10px;padding:8px}
.closing-board{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;align-items:start}
.closing-board .chapter-note{grid-column:1/-1}
.closing-board .chapter-cards{display:flex;flex-direction:column;gap:5px}
.closing-board .chapter-group{padding:8px}
.closing-board .chapter-group-title{font-size:32px;line-height:1.05;margin-bottom:5px;padding:7px}
.closing-board .chapter-player{display:grid!important;grid-template-columns:118px minmax(0,1fr);align-items:center;gap:8px;padding:5px;min-height:92px}
.closing-board .chapter-photo{height:82px!important;max-width:118px}
.closing-board .chapter-crest{width:40px;height:40px;top:3px;right:3px;padding:3px;border-radius:6px}
.closing-board .chapter-details{padding:2px;text-align:left}
.closing-board .chapter-name{font-size:25px;line-height:1.04}
.closing-board .chapter-details small{font-size:18px;line-height:1;display:block;margin:3px 0 2px}
.closing-board .chapter-projections{margin-top:3px;gap:4px}
.closing-board .chapter-projections span{font-size:14px;line-height:1;padding:2px 4px;display:flex;align-items:center;justify-content:space-between;gap:3px}
.closing-board .chapter-projections b{font-size:25px;display:inline;line-height:1}
.verdict-board{width:100%;display:flex;flex-direction:column;gap:15px}
.verdict-board .big.verdict{padding:38px 32px}
.verdict-board .verdict-label{font-size:114px}
.verdict-board .verdict-name{font-size:58px}
.verdict-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px}
.verdict-metrics>div{border-radius:14px;background:var(--chapter-surface);padding:20px 8px;text-align:center;border:2px solid #fff}
.verdict-metrics b{display:block;color:#007D5A;font:62px H}
.verdict-metrics span{font:25px H;color:#37003C}
.verdict-board .evidence-note{background:#ffffffed;border-radius:10px;padding:10px;color:#4E3150}
'''


def page(title, content, caption, fonts, brand, gw, panel='', *, chapter='intro'):
    font_css = ''.join(f'@font-face{{font-family:{name};src:url(data:font/ttf;base64,{font})}}'
                       for name, font in zip(('H', 'B'), fonts))
    match = re.search(r'data-position="([^"]+)"', panel)
    position = match[1] if match else ''
    if chapter not in ('intro', 'buy', 'sell', 'hold', 'closing'):
        raise ValueError('Unknown visual chapter')
    return (f'<!doctype html><html><meta charset="utf-8"><style>{font_css}{CSS}</style><body data-chapter="{chapter}">'
            f'{rails(brand, title, gw, position, chapter)}<main class="{"with-player" if panel else ""}">'
            f'<section class="analysis">{content}</section>{panel}</main>'
            f'<div class="caption{" caption--player" if panel else ""}">{html.escape(caption)}</div></body></html>')


def check_layout(tab):
    """Fit long labels and verify settled geometry before any frame is encoded."""
    tab.evaluate('''() => {
      // Measure the complete layout, not transient transforms during entry motion.
      for (const animation of document.getAnimations()) {
        animation.pause();
        animation.currentTime = 2000;
      }
      for (const element of document.querySelectorAll('h1,h2')) {
        let size = parseFloat(getComputedStyle(element).fontSize);
        while (element.scrollWidth > element.clientWidth && size > 26) element.style.fontSize = `${--size}px`;
      }
      // Longer official player names may wrap. Compact whitespace before ever
      // considering a smaller label, and preserve every row and statistic.
      const stack = document.querySelector('.forecast-stack');
      const analysis = document.querySelector('.analysis');
      if (stack && stack.getBoundingClientRect().height > analysis.clientHeight) {
        stack.classList.add('compact-peers');
        for (const cell of stack.querySelectorAll('.peer-table td:first-child')) {
          cell.style.whiteSpace = 'nowrap';
          let size = parseFloat(getComputedStyle(cell).fontSize);
          while (cell.scrollWidth > cell.clientWidth + 1 && size > 24) cell.style.fontSize = `${--size}px`;
          if (cell.scrollWidth > cell.clientWidth + 1) cell.style.whiteSpace = 'normal';
        }
      }
      // Keep all caption words in the reserved lane; never hide overflow.
      const caption = document.querySelector('.caption');
      let size = parseFloat(getComputedStyle(caption).fontSize);
      while (caption.scrollHeight > caption.clientHeight + 2 && size > 24) caption.style.fontSize = `${--size}px`;
    }''')
    failures = tab.evaluate('''() => {
      const failures = [];
      for (const image of document.images) if (!image.complete || !image.naturalWidth) failures.push('image');
      const main = document.querySelector('main').getBoundingClientRect();
      const analysis = document.querySelector('.analysis').getBoundingClientRect();
      for (const element of document.querySelectorAll('.analysis, .analysis > *, .player-panel, .five-weeks, .fixture, .chart-fixture, .evidence-metric, .recent-summary>div, .evidence-board, .forecast-stack, .peer-board, .peer-table, .peer-table td, .peer-table th, .chapter-board, .chapter-group, .chapter-player, .chapter-name, .chapter-photo, .chapter-details, .chapter-projections span, .verdict-board, .verdict-metrics>div, .caption, h1, h2')) {
        const r = element.getBoundingClientRect();
        if (r.x < 0 || r.right > 1921 || r.y < 0 || r.bottom > 975 ||
            element.scrollWidth > element.clientWidth + 2) failures.push(element.className || element.tagName);
        if ((element.matches('.analysis') && (r.y < main.y - 1 || r.bottom > main.bottom + 1)) ||
            (element.matches('.analysis,.player-panel,.caption,.evidence-board,.peer-board,.chapter-board,.chapter-group,.chapter-player,.chapter-details') && element.scrollHeight > element.clientHeight + 2)) failures.push('content-height');
        if (element.matches('.analysis > *, .forecast-stack > *') &&
            (r.y < analysis.y - 1 || r.bottom > analysis.bottom + 1)) failures.push('analysis-boundary');
      }
      return failures;
    }''')
    if failures:
        raise ValueError('Day 2 slide layout failed: ' + ', '.join(sorted(set(failures))))


def brand_card(image, root, title, gw, font):
    """Compose existing card within the same safe rails as the HTML scenes."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    w, h = image.size
    canvas = gradient_background((w, h)).convert('RGB')
    x, y = lambda v: round(v * w / 1920), lambda v: round(v * h / 1080)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x(40), y(16), x(1880), y(128)), radius=y(14), outline=VIOLET, width=max(1,y(2)))
    def asset(filename, box):
        im = artwork(Path(root)/filename).copy()
        im.thumbnail((x(box[2]-box[0]),y(box[3]-box[1])), Image.Resampling.LANCZOS)
        canvas.paste(im,(x((box[0]+box[2])/2)-im.width//2,y((box[1]+box[3])/2)-im.height//2),im)
    asset('1.png',(64,24,364,116)); asset('2.png',(1616,24,1856,116))
    label = f'{title} · GW{gw}'
    category=title.split()[0].upper() if title.split() else ''
    category_colour={'BUY':'#00F578','HOLD':'#FFD83D','SELL':'#FF5252'}.get(category)
    if category_colour:
        draw.rounded_rectangle((x(390),y(27),x(1570),y(116)),radius=y(10),fill=INK)
    size=52
    while draw.textlength(label, font=ImageFont.truetype(str(font), y(size))) > x(1150):
        size-=1
    draw.text((x(990),y(72)),label,font=ImageFont.truetype(str(font),y(size)),fill=category_colour or INK,anchor='mm')
    content=image.crop((x(40),y(86),x(1880),y(985)))
    # Keep the hero fully inside the native 16:9 canvas, clear of reminders at y=932.
    top, bottom = y(134), y(926)
    fitted=ImageOps.contain(content,(x(1840),bottom-top),Image.Resampling.LANCZOS)
    canvas.paste(fitted,((w-fitted.width)//2,top+(bottom-top-fitted.height)//2))
    return canvas
