"""Narration-led evidence boards using existing canonical/FPL values only."""
import html
import math
import re
import unicodedata
from html.parser import HTMLParser

from day2.script_presentation import image_uri
from day2.script_theme import relative_band
from video_studio.production_preflight import checked_asset


def esc(value):
    return html.escape(str(value),quote=True)


def focus(key, phrases):
    return f'data-focus="{esc(key)}" data-cue="{esc(phrases)}"'


def metrics(title, items, *, note='Official FPL observations'):
    rows=''.join(f'<div class="evidence-metric" {focus(key,cues)}><span>{esc(label)}</span><b>{esc(value)}</b></div>'
                 for key,label,value,cues in items)
    return f'<div class="evidence-board"><div class="evidence-title">{esc(title)}</div>{rows}<div class="evidence-note">{esc(note)}</div></div>'


def crest(ctx, club_code):
    record=ctx.get('assets',{}).get('crests',{}).get(club_code)
    return f'<img class="fixture-crest" src="{image_uri(checked_asset(record))}" alt="">' if record else ''


def point_bar(value, values, *, decimals=None):
    high=max(0.,max(values));low=min(0.,min(values));span=max(1.,high-low)
    baseline=-low/span*100
    height=abs(value)/span*100
    bottom=baseline if value>=0 else baseline-height
    label = f'{value:.1f}' if decimals == 1 else f'{value:g}'
    band = relative_band(value, values)
    return (f'<div class="bar-track"><strong class="chart-value">{label}</strong><div class="plot-area">'
        f'<div class="zero-line" style="bottom:{baseline:.2f}%"></div>'
        f'<div class="forecast-bar{" negative" if value<0 else ""}" data-band="{band}" style="height:{height:.2f}%;bottom:{bottom:.2f}%"></div></div></div>')


def chart_key():
    return '<span class="bar-key"><i data-band="high"></i> HIGH <i data-band="mid"></i> MID <i data-band="low"></i> LOW <i data-band="level"></i> LEVEL</span>'


def shown(value):
    return 'N/A' if value is None else value


def fixture_chart(row, ctx, name):
    weeks=row['weeks'][:6]
    points=[w['xpts'] for w in weeks]
    columns=[]
    for week in weeks:
        fx=week['fixtures']
        # Each fixture remains distinct in double gameweeks; blanks retain a zero bar.
        games=''.join(f'<div class="chart-fixture" style="background:{f["fill"]};color:{f["foreground"]}">'
            f'{crest(ctx,f.get("opponent_club_code"))}<b>{esc(f["opponent"])} ({esc(f["venue"])})</b>'
            f'<span>FDR {esc(f["fdr_text"])}</span><span>{f["xpts"]:.1f} xPts</span></div>' for f in fx)
        if not fx:games='<div class="chart-fixture chart-blank"><b>BLANK</b><span>No fixture</span><span>0.0 xPts</span></div>'
        aliases='|'.join([f'gameweek {week["gw"]}',f'GW{week["gw"]}']+[f.get('name',f['opponent']) for f in fx])
        columns.append(f'<div class="forecast-column" {focus("gw"+str(week["gw"]),aliases)}>'
            f'<label>GW{week["gw"]}</label>{point_bar(week["xpts"],points,decimals=1)}{games}</div>')
    double=' double-fixture-chart' if any(len(w['fixtures'])>1 for w in weeks) else ''
    return (f'<div class="evidence-board"><div class="evidence-title">Next six gameweeks · projected points</div>'
        f'<div class="fixture-chart{double}">{"".join(columns)}</div><div class="evidence-note">{chart_key()} · Relative to this series · H home / A away</div></div>')


def recent_chart(row, ctx, values):
    history=sorted(ctx.get('history',{}).get(row['player_id'],[]),key=lambda h:h['kickoff_time'])[-5:]
    keeper=values.get('position') == 'goalkeeper' or row.get('position') == 1
    role_metrics=(
        ('last5_saves','Saves · last 5','saves'),
        ('last5_cs','Clean sheets · last 5','clean sheets')) if keeper else (
        ('last5_ga','Goals + assists · last 5','goals and assists|goal involvements'),
        ('last5_xgi','xG + xA · last 5','expected goal involvements|expected goals and assists|expected involvement'))
    if not history:
        return metrics('Recent performance',[(k,label,shown(values.get(k)),cues) for k,label,cues in (
            ('form','Form · last three gameweeks','form|last three'),
            ('last5_starts','Starts · last five matches','starts'), *role_metrics)]).replace('evidence-board','evidence-board compact-board',1)
    all_points=[h['total_points'] for h in history]
    teams={t['id']:t for t in ctx.get('roster',{}).get('teams',[])}
    bars=[]
    for i,h in enumerate(history):
        team=teams.get(h['opponent_team'],{})
        points=h['total_points']
        label=f'{team.get("short_name","Opponent")} ({"H" if h["was_home"] else "A"})'
        aliases=f'gameweek {h["round"]}|{team.get("name","")}'
        bars.append(f'<div class="recent-column" {focus("match"+str(i),aliases)}><label>GW{h["round"]}</label>'
            f'{point_bar(points,all_points)}'
            f'{crest(ctx,team.get("code"))}<strong>{esc(label)}</strong></div>')
    summaries=''.join(f'<div {focus(k,cues)}><b>{esc(shown(values.get(k)))}</b><span>{esc(label)}</span></div>'
                      for k,label,cues in (('form','Form · last 3 GWs','form|last three gameweeks'),*role_metrics))
    return (f'<div class="evidence-board"><div class="evidence-title">Last five matches · actual FPL points</div>'
        f'<div class="recent-chart">{"".join(bars)}</div><div class="recent-summary">{summaries}</div>'
        f'<div class="evidence-note">{chart_key()} · Relative to these completed matches</div></div>')


def forecast_board(row, ctx, key, values):
    items=[('next_mins','Minutes · next gameweek',values['next_mins'],'minutes'),
           ('next_xpts','xPts · next gameweek',f"{float(values['next_xpts']):.1f}",'expected points|projected points|point projection|point estimate|points next gameweek|points for the next'),
           ('next5_xpts','xPts · next five gameweeks',f"{float(values['next5_xpts']):.1f}",'next five|five gameweeks|five weeks')]
    head=metrics('Forecast · estimates',items,note='Canonical forecast · no guarantee of returns')
    peers=ctx.get('picked',{}).get(key,[])
    if not peers:return head
    from day2.script_narration import player_name
    rows=[]
    for player in peers:
        other=ctx['rows'][player['id']]
        total=sum(w['xpts'] for w in other['weeks'][:5])
        selected=player['id']==row['player_id']
        rows.append(f'<tr class="{"selected-player" if selected else ""}"><td>{esc(player_name(player))}</td>'
            f'<td>£{player["now_cost"]/10:.1f}m</td><td>{other["weeks"][0]["xpts"]:.1f}</td><td>{total:.1f}</td></tr>')
    return '<div class="forecast-stack">'+head.replace('evidence-board','evidence-board forecast-summary',1)+(
        '<div class="peer-board"><div class="evidence-title">This episode’s '+esc(key.lower())+' selections</div>'
        '<table class="peer-table"><tr><th>Player</th><th>Price</th><th>Next GW</th><th>Next 5</th></tr>'
        +''.join(rows)+'</table></div></div>')


def selection_assets(ctx, player):
    """All chapter/review cards use the same identity-checked official assets."""
    row=ctx['rows'][player['id']]
    entry=ctx['assets']['players'][player['id']]
    if (entry['player_id'],entry['player_code'],entry['team_id'],entry['club_code']) != (
            row['player_id'],row['player_code'],row['team_id'],row['club_code']):
        raise ValueError('Chapter player image identity mismatch')
    return row, image_uri(checked_asset(entry['portrait']),trim=True), image_uri(checked_asset(entry['crest']))


def chapter_board(ctx, category=None, *, closing=False):
    """Useful full-page chapter introduction and final visual verdict shortlist."""
    from day2.script_narration import player_name
    from math import fsum
    labels={'BUY':'BUY TARGETS','HOLD':'HOLD WATCH','SELL':'SELL ALERTS'}
    groups=[]
    for key in ('BUY','HOLD','SELL') if closing else (category,):
        players=ctx['picked'][key]
        if not 1<=len(players)<=5:raise ValueError('Invalid chapter selection count')
        cards=[]
        for i,player in enumerate(players,1):
            row,portrait,badge=selection_assets(ctx,player)
            name=player_name(player);price=player['now_cost']/10
            display_name = player.get('web_name') or name
            next_points=row['weeks'][0]['xpts'];total=fsum(w['xpts'] for w in row['weeks'][:5])
            club=ctx.get('clubs',{}).get(row['team_id'],'')
            pos={1:'GK',2:'DEF',3:'MID',4:'FWD'}.get(row['position'],row['position'])
            cards.append(f'<div class="chapter-player" {focus(key+str(i),name)}>'
                         f'<div class="chapter-photo"><img class="chapter-portrait" src="{portrait}" alt="{esc(name)}">'
                         f'<img class="chapter-crest" src="{badge}" alt="Club crest"></div>'
                         f'<div class="chapter-details"><b class="chapter-name">{esc(display_name)}</b>'
                         f'<small>{esc(club)} · {esc(pos)} · £{price:.1f}m</small>'
                         f'<div class="chapter-projections"><span><b>{next_points:.1f}</b> NEXT GW</span>'
                         f'<span><b>{total:.1f}</b> NEXT 5</span></div></div></div>')
        groups.append(f'<div class="chapter-group" data-category="{key.lower()}" data-count="{len(players)}">'
                      f'<div class="chapter-group-title">{labels[key]}</div><div class="chapter-cards">{"".join(cards)}</div></div>')
    mode=' closing-board' if closing else ''
    return f'<div class="chapter-board{mode}">{"".join(groups)}<div class="chapter-note">Current selections · verified expected points (estimates) · £m current price</div></div>'


def verdict_board(key, values):
    label={'BUY':'BUY','SELL':'SELL','HOLD':'HOLD'}.get(key,'VERDICT')
    advice={'BUY':'Transfer target','SELL':'Consider selling','HOLD':'Keep this player'}.get(key,'Decision')
    return (f'<div class="verdict-board"><div class="big verdict"><span class="verdict-label">{label}</span>'
            f'<span class="verdict-name">{advice}</span></div><div class="verdict-metrics">'
            f'<div><b>£{esc(values.get("price","N/A"))}m</b><span>CURRENT PRICE</span></div>'
            f'<div><b>{esc(values["next_xpts"])}</b><span>NEXT GW xPts</span></div>'
            f'<div><b>{esc(values["next5_xpts"])}</b><span>NEXT FIVE xPts</span></div>'
            f'</div><div class="evidence-note">Projected returns are estimates. Decide against your own squad and transfer budget.</div></div>')


def tokens(text):
    normalized=unicodedata.normalize('NFKD',text).casefold()
    return re.findall(r'[a-z0-9]+',normalized)


def narration_focus(content, word_cues):
    """Match actual spoken phrases; unmatched data stays visible without guessed timing."""
    class Targets(HTMLParser):
        def __init__(self):super().__init__();self.targets=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if attrs.get('data-focus') and attrs.get('data-cue'):
                self.targets.append((attrs['data-focus'],attrs['data-cue']))
    parser=Targets();parser.feed(content)
    words=[];starts=[]
    for cue in word_cues:
        for word in tokens(cue['text']):words.append(word);starts.append(cue['start'])
    matches={}
    for target,phrases in parser.targets:
        for phrase in phrases.split('|'):
            wanted=tokens(phrase)
            if not wanted:continue
            for i in range(len(words)-len(wanted)+1):
                if words[i:i+len(wanted)]==wanted:
                    # Prefer the more specific phrase if targets share a timestamp.
                    start=starts[i]
                    if start not in matches or len(wanted)>matches[start][1]:
                        matches[start]=(target,len(wanted))
                    break
    return [{'start':start,'target':target} for start,(target,_) in sorted(matches.items())]


def frame_clock(seconds, fps, events):
    count=math.ceil(seconds*fps)
    frames=set(range(min(count,math.ceil(1.6*fps))))
    frames.update(math.ceil(e['start']*fps) for e in events if 0<=e['start']<seconds)
    return [i/fps for i in sorted(frames) if i<count]


def apply_focus(tab, events, elapsed):
    active=next((e['target'] for e in reversed(events) if e['start']<=elapsed),None)
    tab.evaluate('''active=>document.querySelectorAll('[data-focus]').forEach(e=>e.classList.toggle('speaking',e.dataset.focus===active))''',active)
