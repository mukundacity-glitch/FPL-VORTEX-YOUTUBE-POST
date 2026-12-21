"""One HTML renderer for interactive sheets and exact 8K UHD PNG exports."""
from __future__ import annotations

import csv
import html
import json
import os
from pathlib import Path
from statistics import mean
from decimal import Decimal, ROUND_HALF_DOWN
from datetime import timedelta
from .schedule import LEAD_IN_DAYS, instant



SOCIAL_MARKS = {
    "x": '<path d="M18.9 2H22l-6.8 7.8L23.2 22h-6.3L12 14.6 5.5 22H2.3l7.9-9L.8 2h6.5l4.5 6.8L18.9 2Zm-1.1 18h1.8L6.3 3.9H4.4L17.8 20Z"/>',
    "youtube": '<path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.6 12 3.6 12 3.6s-7.5 0-9.4.5A3 3 0 0 0 .5 6.2 31 31 0 0 0 0 12a31 31 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.5 9.4.5 9.4.5s7.5 0 9.4-.5a3 3 0 0 0 2.1-2.1A31 31 0 0 0 24 12a31 31 0 0 0-.5-5.8ZM9.6 15.6V8.4l6.3 3.6-6.3 3.6Z"/>',
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.5" cy="6.5" r="1.2"/>'
}


def aggregate(rows: list[dict], weeks: list[int], mode: str = "overall") -> dict:
    """Average FDR/CS per fixture, goals per gameweek including real blank zeros."""
    return {"fdr": mean(r[mode + "_fdr"] for r in rows) if rows else None,
            "goals": sum(r["projected_goals"] for r in rows) / len(weeks),
            "cs": mean(r["cs_probability"] for r in rows) if rows else None}


def rating(row: dict, mode: str) -> float | None:
    """Official ratings may be missing; do not silently substitute VORTEX."""
    return row.get('official_fdr') if mode == 'official' else row.get(mode + '_fdr')


def ordered_teams(payload: dict, weeks: list[int], kind: str, mode: str = 'overall') -> list[dict]:
    """Sort on remaining fixtures for the season map; blanks remain undefined."""
    from .views import eligible
    def key(team):
        values = [rating(r,mode) for r in eligible(payload['rows'],kind) if r['team_id']==team['id'] and (kind=='season' or r['gameweek'] in weeks) and rating(r,mode) is not None]
        if kind in ('cs','goals'):
            rows = [r for r in payload['rows'] if r['team_id']==team['id'] and r['gameweek'] in weeks]
            score = mean(r['cs_probability' if kind=='cs' else 'projected_goals'] for r in rows) if rows else 0
            return (not rows, -score, team['name'])
        return (not values, mean(values) if values else 0, team['name'])
    return sorted(payload['teams'], key=key)


def rounded_metric(metric, value):
    """Display precision first; exact halfway values round to the lower number."""
    if value is None:
        return None
    d = Decimal(str(value))
    if metric == 'cs':
        return (d * 100).quantize(Decimal('1'), rounding=ROUND_HALF_DOWN)
    return d.quantize(Decimal('.1' if metric == 'fdr' else '.01'), rounding=ROUND_HALF_DOWN)


def metric_band(metric, value):
    v = rounded_metric(metric, value)
    if v is None:
        return 'unknown'
    if metric == 'fdr':
        return 'green' if v <= Decimal('2.6') else 'cyan' if v <= Decimal('3.5') else 'grey' if v <= Decimal('4.0') else 'red'
    if metric == 'goals':
        # The specified 1.01–1.09 gap stays in the lower numerical grey band.
        return 'green' if v > Decimal('1.50') else 'cyan' if v >= Decimal('1.10') else 'grey' if v >= Decimal('.61') else 'red'
    if metric == 'cs':
        return 'green' if v > 40 else 'cyan' if v >= 29 else 'grey' if v >= 16 else 'red'
    raise ValueError(metric)


def metric_text(metric, value):
    v = rounded_metric(metric, value)
    return '—' if v is None else str(v) + ('%' if metric == 'cs' else '')


def empty_fixture_cell(description: str, *, track: str = '', span: int = 1) -> str:
    """Use one neutral marker for an empty grid cell, with context available in HTML."""
    detail = html.escape(description, quote=True)
    return (f'<td colspan="{span}" class="blank empty-fixture {track}" '
            f'title="{detail}" aria-label="{detail}">—</td>')


def fixture_cell(row: dict, mode: str, config: dict, schedule: bool = False, kind: str = 'rolling') -> str:
    """Opponent, explicit venue and number carry meaning independently of colour."""
    value = rating(row, mode)
    metric = 'cs' if kind == 'cs' else 'goals' if kind == 'goals' else 'fdr'
    shown_value = row['cs_probability'] if metric == 'cs' else row['projected_goals'] if metric == 'goals' else value
    colour = metric_band(metric, shown_value)
    if kind == 'favourable' and colour not in ('green', 'cyan'):
        colour = 'muted-fixture'
    label = f"{row['opponent']} [{row['venue']}]" if kind not in ('season','rolling-fdr') else f"{row['opponent']}[{row['venue']}]"
    tooltip = f"{row['team']} vs {row['opponent']} · venue {row['venue']} · VORTEX A {row['attack_fdr']:g} / D {row['defence_fdr']:g} / overall {row['overall_fdr']:g} · Official {row.get('official_fdr') or 'unknown'} · xG {row['projected_goals']:.2f} for / {row['projected_goals_against']:.2f} against · W/D/L {row['win_probability']:.0%}/{row['draw_probability']:.0%}/{row['loss_probability']:.0%} · CS {row['cs_probability']:.0%} · {row['status']} · {row.get('rest_basis','unknown')}"
    interval = row.get('score_interval')
    if interval and row.get('score_interval_level') == .8:
        tooltip += f" · 80% conditional goals outcome interval {interval['lower']}–{interval['upper']} (mass {interval['mass']:.0%}; not a parameter confidence interval)"
    if row.get('kickoff'):
        tooltip += ' · Kickoff ' + row['kickoff']
    if row.get('rest_days') is not None:
        tooltip += f" · Rest {row['rest_days']*24:.0f}h" + (' · SHORT REST' if row.get('short_rest') else '')
    if row.get('market_weight',0)>0 and row.get('market_as_of_utc'):
        tooltip += f" · Fresh market quote {row['market_as_of_utc']} · blend weight {row['market_weight']:.0%}"
    elif not row.get('finished'):
        tooltip += ' · Model-only: no accepted fresh quote'
    if row.get('finished'):
        tooltip += f" · FT {row.get('actual_goals_for','?')}–{row.get('actual_goals_against','?')}"
    content = f'<b>{html.escape(label)}</b><span class="fdr-value">{metric_text(metric, shown_value)}</span>'
    if kind == 'rolling':
        content += f'<span class="stack-metric {metric_band("cs", row["cs_probability"])}">{metric_text("cs", row["cs_probability"])}</span>'
        content += f'<span class="stack-metric {metric_band("goals", row["projected_goals"])}">{metric_text("goals", row["projected_goals"])}</span>'
    if row.get('finished') and kind not in ('rolling', 'season', 'rolling-fdr'):
        content += f'<small>FT {row.get("actual_goals_for","?")}–{row.get("actual_goals_against","?")}</small>'
    if schedule:
        date = (row.get('kickoff') or '')
        content += f'<small>{date[8:10]}/{date[5:7]} {date[11:16]} UTC</small>' if date else '<small>DATE TBC</small>'
        days = row.get('rest_days')
        text = 'REST ?' if days is None else f'{days:.2f}d · ' + ('ALL CLUB' if row['rest_basis']=='all club competitions' else 'PL / KNOWN')
        content += f'<small class="{"risk" if row.get("short_rest") else "rest"}">{text}' + (' · &lt;3d RISK' if row.get('short_rest') else '') + '</small>'
        for event in row.get('schedule_events',[]):
            tip = f"{event['type']}: {event.get('opponent','window')} · {event['start_utc']} · {event['source']}"
            content += f'<small class="event" data-type="{event["type"]}" title="{html.escape(tip,quote=True)}">{html.escape(event["type"])} {event["start_utc"][8:10]}/{event["start_utc"][5:7]} {html.escape(event.get("opponent", ""))} {html.escape(event.get("venue",""))}</small>'
    return f'<button class="fixture {colour}{" played" if row.get("finished") else ""}" data-tip="{html.escape(tooltip,quote=True)}" aria-label="{html.escape(tooltip,quote=True)}">{content}</button>'


def rolling_table(payload, weeks, assets, config, mode):
    """Eight-GW broadcast board: separate FDR, goals and CS columns per week."""
    from .views import next_gameweek
    current = next_gameweek(payload)
    head = f'<thead><tr><th rowspan="2" class="team">RANK / CLUB / {len(payload["teams"])}</th>'
    for week in weeks:
        head += f'<th colspan="3" class="gw-head {"current" if week==current else ""}">GW{week}</th>'
    head += ('<th class="avg summary-start" rowspan="2">Σ<br>GOALS</th><th class="avg" rowspan="2">AVG<br>CS %</th><th class="avg" rowspan="2">AVG<br>FDR</th></tr><tr>' if payload.get('rotation_view') else '<th class="avg summary-start" rowspan="2">AVG<br>FDR</th><th class="avg" rowspan="2">Σ<br>GOALS</th><th class="avg" rowspan="2">AVG<br>CS %</th></tr><tr>')
    if payload.get('pl_six_view'):
        head = head.replace('Σ<br>GOALS', 'TOTAL<br>PROJ GOALS').replace('AVG<br>CS %</th>', 'AVG<br>CS %</th><th class="avg" rowspan="2">EXPECTED<br>CS</th>')
    head += ''.join('<th class="gw-start">FDR</th><th>PROJ<br>GOALS</th><th>CS<br>ODDS %</th>' for _ in weeks) + '</tr></thead><tbody>'
    body = []
    for team in ordered_teams(payload,weeks,'rolling',mode):
        rows = [r for r in payload['rows'] if r['team_id']==team['id'] and r['gameweek'] in weeks]
        values = [rating(r,mode) for r in rows if rating(r,mode) is not None]
        avg = mean(values) if values else None
        if payload.get('pl_six_view'):
            from .horizon_totals import total
            goals = total(rows, 'projected_goals')
        else:
            goals = sum(r['projected_goals'] for r in rows) if rows else None
        avg_goals = goals / len(rows) if rows and goals is not None else None
        cs = mean(r['cs_probability'] for r in rows) if rows else None
        expected_cs = total(rows, 'cs_probability') if payload.get('pl_six_view') else None
        badge = assets['badges'].get(str(team['id']))
        logo = f'<img src="{badge}" alt="">' if badge else ''
        line = f'<tr data-team="{team["id"]}" data-name="{html.escape(team["name"],quote=True)}" data-fdr="{avg if avg is not None else 99}" data-goals="{goals if goals is not None else -1}" data-cs="{cs if cs is not None else -1}" data-ecs="{expected_cs if expected_cs is not None else -1}"><th class="team" scope="row"><span class="rank" aria-hidden="true"></span>{logo}<span>{html.escape(team["name"])}</span></th>'
        for week in weeks:
            games = sorted((r for r in rows if r['gameweek']==week),key=lambda r:r.get('kickoff') or '')
            if not games:
                line += empty_fixture_cell('No Premier League fixture assigned to this gameweek',
                                           track='gw-start', span=3)
                continue
            n = len(games)
            line += f'<td class="rolling-metric gw-start" data-count="{n}">' + ''.join(fixture_cell(r,mode,config,kind='rolling-fdr') for r in games) + '</td>'
            for metric, key in (('goals','projected_goals'),('cs','cs_probability')):
                def metric_cell(r):
                    span = f'<span class="number {metric_band(metric,r[key])}">'
                    value = metric_text(metric,r[key])
                    interval = r.get('score_interval')
                    if payload.get('pl_six_view') and metric == 'goals' and interval and r.get('score_interval_level') == .8:
                        value += f'<small class="goal-interval"> [{interval["lower"]}–{interval["upper"]}]</small>'
                    return span + value + '</span>'
                line += f'<td class="rolling-metric" data-count="{n}">' + ''.join(metric_cell(r) for r in games) + '</td>'
        summary = [('fdr',avg,avg),('goals',goals,avg_goals),('cs',cs,cs)]
        if payload.get('rotation_view'):
            summary = summary[1:] + summary[:1]
        for index,(metric,value,band_value) in enumerate(summary):
            coverage = f'<small>{len(rows)} FX</small>' if payload.get('pl_six_view') and metric == 'goals' else ''
            line += f'<td class="avg {"summary-start" if index==0 else ""} {metric_band(metric,band_value)}">{metric_text(metric,value)}{coverage}</td>'
        if payload.get('pl_six_view'):
            line += f'<td class="avg {metric_band("cs",cs)}">{metric_text("goals",expected_cs)}</td>'
        body.append(line+'</tr>')
    cols = ('<colgroup><col class="club-track">'
            + '<col class="fixture-track"><col><col>' * len(weeks)
            + '<col class="summary-track">' * (4 if payload.get('pl_six_view') else 3) + '</colgroup>')
    return f'<table class="rolling-grid" style="--rolling-weeks:{len(weeks)}">{cols}{head}'+''.join(body)+'</tbody></table>'


def rotation_table(payload, weeks, assets, config, mode):
    """One next-GW board, sorted by average displayed FDR, with known recovery."""
    header = '<thead><tr><th class="team">RANK / CLUB</th><th>FIXTURE / FDR</th><th>PROJECTED GOALS</th><th>CS ODDS</th><th>RECOVERY / ROTATION</th><th class="avg">AVG FDR</th></tr></thead>'
    body = []
    for t in ordered_teams(payload, weeks, 'rolling', mode):
        games = sorted((r for r in payload['rows'] if r['team_id']==t['id'] and r['gameweek'] in weeks), key=lambda r:r.get('kickoff') or '')
        ratings = [rating(r,mode) for r in games if rating(r,mode) is not None]
        avg = mean(ratings) if ratings else None
        g = sum(r['projected_goals'] for r in games) if games else None
        cs = mean(r['cs_probability'] for r in games) if games else None
        badge = assets['badges'].get(str(t['id']))
        logo = f'<img src="{badge}" alt="">' if badge else ''
        line = f'<tr data-team="{t["id"]}" data-name="{html.escape(t["name"],quote=True)}" data-fdr="{avg if avg is not None else 99}" data-goals="{g if g is not None else -1}" data-cs="{cs if cs is not None else -1}"><th class="team" scope="row"><span class="rank"></span>{logo}<span>{html.escape(t["name"])}</span></th>'
        if not games:
            line += empty_fixture_cell('No eligible next-GW fixture',span=4)
        else:
            line += '<td class="rotation-fixtures">' + ''.join(fixture_cell(r,mode,config,kind='rolling-fdr') for r in games) + '</td>'
            for metric, field in (('goals','projected_goals'),('cs','cs_probability')):
                line += '<td>' + ''.join(f'<span class="number {metric_band(metric,r[field])}">{metric_text(metric,r[field])}</span>' for r in games) + '</td>'
            rests=[]
            for r in games:
                days=r.get('rest_days')
                known=r.get('rest_basis') == 'all club competitions'
                label='UNKNOWN' if days is None else f'{days*24:.0f}h · ' + ('SHORT REST' if r.get('short_rest') else 'KNOWN REST')
                if days is not None and not known:
                    label += ' *'
                tip=html.escape(str(r.get('rest_basis','unknown'))+'; kickoff-to-kickoff interval, not a predicted lineup',quote=True)
                rests.append(f'<span class="rotation-rest {"risk" if r.get("short_rest") else "rest"}" data-tip="{tip}">{html.escape(label)}</span>')
            line += '<td>' + ''.join(rests) + '</td>'
        line += f'<td class="avg {metric_band("fdr",avg)}">{metric_text("fdr",avg)}</td></tr>'
        body.append(line)
    cols='<colgroup><col style="width:16%"><col style="width:22%"><col style="width:17%"><col style="width:13%"><col style="width:22%"><col style="width:10%"></colgroup>'
    return '<table class="rotation-grid">'+cols+header+'<tbody>'+''.join(body)+'</tbody></table>'


def table(payload: dict, weeks: list[int], assets: dict, config: dict, kind: str = 'rolling', mode: str = 'overall') -> str:
    """Three coordinated views, honest summaries and stable identities after sorting."""
    from .views import eligible, next_gameweek
    if kind == 'calendar' and payload.get('display_next_matches'):
        from .competition_slots import competition_slots
        return competition_slots(payload, assets, config, mode)
    if kind in ('calendar','timeline') and weeks:
        return calendar_table(payload, weeks, assets, config, kind, mode)
    if not weeks:
        return '<p class="empty">Season complete. Rolling planning resumes when the next season fixtures are published.</p>'
    if kind == 'rolling':
        return rolling_table(payload,weeks,assets,config,mode)
    if kind == 'rotation':
        return rotation_table(payload,weeks,assets,config,mode)
    span = 1
    current = next_gameweek(payload)
    header = f'<thead><tr><th rowspan="2" class="team">CLUB / {len(payload["teams"])}</th>'
    for week in weeks:
        header += f'<th colspan="{span}" class="{"current" if week==current else ""}">GW{week}' + (' · NOW' if week==current and kind!='season' else '') + '</th>'
    summary_label = 'AVG<br>CS %' if kind=='cs' else 'AVG<br>GOALS' if kind=='goals' else 'AVG<br>FDR'
    summary_headers = f'<th class="avg summary-start" rowspan="2">{summary_label}</th>' + ('<th class="avg" rowspan="2">AVG<br>CS %</th><th class="avg" rowspan="2">AVG<br>GOALS</th>' if kind=='rolling' else '')
    header += summary_headers + '</tr><tr>' + ''.join('<th>OPP / FDR<br>CS % / GOALS</th>' if kind=='rolling' else '<th>Fixture / rest</th>' if kind=='schedule' else '<th>CS ODDS %</th>' if kind=='cs' else '<th>PROJ GOALS</th>' if kind=='goals' else '<th>OPP / FDR</th>' for _ in weeks) + '</tr></thead><tbody>'
    body=[]
    for team in ordered_teams(payload,weeks,kind,mode):
        rows=[r for r in payload['rows'] if r['team_id']==team['id'] and r['gameweek'] in weeks]
        counted=eligible([r for r in payload['rows'] if r['team_id']==team['id']],kind) if kind=='season' else rows
        values=[rating(r,mode) for r in counted if rating(r,mode) is not None]
        avg=mean(values) if values else None;goals=mean(r['projected_goals'] for r in counted) if counted else None;cs=mean(r['cs_probability'] for r in counted) if counted else None
        image=assets['badges'].get(str(team['id']))
        logo=f'<img src="{image}" alt="">' if image else ''
        line=f'<tr data-team="{team["id"]}" data-name="{html.escape(team["name"],quote=True)}" data-fdr="{avg if avg is not None else 99}" data-goals="{goals if goals is not None else -1}" data-cs="{cs if cs is not None else -1}"><th scope="row" class="team">{logo}<span>{html.escape(team["name"])}</span></th>'
        for week in weeks:
            fixtures=sorted([r for r in rows if r['gameweek']==week],key=lambda r:r['kickoff'] or '')
            edge=payload.get('swings',{}).get(f"{team['id']}:{week}",{}).get('direction','')
            if not fixtures:
                line += empty_fixture_cell('No Premier League fixture assigned to this gameweek')
                continue
            cell=''.join(fixture_cell(r,mode,config,kind=='schedule',kind) for r in fixtures)
            line+=f'<td class="metric group-start {"current" if week==current else ""}" data-swing="{edge}">' + cell + '</td>'

        summary_metric, summary_value = ('cs', cs) if kind=='cs' else ('goals', goals) if kind=='goals' else ('fdr', avg)
        line+=f'<td class="avg summary-start {metric_band(summary_metric, summary_value)}">'+(f'{metric_text(summary_metric, summary_value)}<small>{len(counted)} FX</small>' if summary_value is not None else '—')+'</td>'
        if kind=='rolling':line+=f'<td class="avg {metric_band("cs", cs)}">{metric_text("cs", cs)}</td><td class="avg {metric_band("goals", goals)}">{metric_text("goals", goals)}</td>'
        body.append(line+'</tr>')
    return ('<table class="season-fdr-grid">' if kind=='season' else '<table>')+header+''.join(body)+'</tbody></table>'


# Original, monochrome trophy glyph. The adjacent feed code identifies the competition.
CUP_ICON = ('<svg class="cup-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            '<path fill="currentColor" d="M6 2h12v2h4v3a6 6 0 0 1-5.2 6L13 16v3h4v3H7v-3h4v-3l-3.8-3'
            'A6 6 0 0 1 2 7V4h4zm0 4H4v1a4 4 0 0 0 2.5 3.7L6 8zm12 0v2l-.5 2.7A4 4 0 0 0 20 7V6z"/>'
            '</svg>')


def competition_label(kind, event):
    """Use explicit competition identity; never infer a competition from a blank."""
    if kind == 'EUROPE':
        competition = ' '.join(str(event.get('competition_code') or event.get('competition') or event.get('competition_name') or '').upper().split())
        return {'UCL':'UCL','UEFA CHAMPIONS LEAGUE':'UCL','CHAMPIONS LEAGUE':'UCL',
                'UEL':'UEL','UEFA EUROPA LEAGUE':'UEL','EUROPA LEAGUE':'UEL',
                'UEC':'UEC','UECL':'UEC','ECL':'UEC','UEFA CONFERENCE LEAGUE':'UEC',
                'UEFA EUROPA CONFERENCE LEAGUE':'UEC','CONFERENCE LEAGUE':'UEC'}.get(competition,'EUR')
    return {'FA_CUP':'FAC','LEAGUE_CUP':'EFL','CHAMPIONSHIP':'CHP',
            'INTERNATIONAL':'INT','CLUB_WORLD_CUP':'CWC','COMMUNITY_SHIELD':'FCS',
            'BREAK':'BRK'}.get(kind,'TBD')


def pending_kickoffs(rows: list[dict], weeks: set[int]) -> dict[int, list[dict]]:
    """A known, unfinished fixture without a kickoff may be pending, not an empty date."""
    by_team = {}
    for row in rows:
        if row['gameweek'] in weeks and 'kickoff' in row and not row['kickoff'] and not row.get('finished'):
            by_team.setdefault(row['team_id'], []).append(row)
    return by_team


def calendar_table(payload, weeks, assets, config, kind, mode):
    """Chronological match-day and recovery boards, from verified dates only."""
    window = set(weeks)
    rows = [r for r in payload['rows'] if r['gameweek'] in window and r.get('kickoff')]
    undated = pending_kickoffs(payload['rows'], window) if kind == 'calendar' else {}
    display_from = payload.get('display_from')
    known = payload.get('supplemental_schedule',{}).get('events',[])
    if display_from:
        from .display_windows import ET
        def date_of(stamp):
            return instant(stamp).astimezone(ET).date()
        all_dates = [date_of(r['kickoff']) for r in rows] + [date_of(e['start_utc']) for e in known]
        first = date_of(display_from)
        dates = sorted(set(all_dates))
    elif rows:
        first = min(instant(r['kickoff']).date() for r in rows)
        last = max(instant(r['kickoff']).date() for r in rows)
        if (last-first).days > 90:
            raise ValueError('Date window too wide for daily calendar')
        start = first - timedelta(days=LEAD_IN_DAYS) if kind == 'calendar' else first
        dates = [start+timedelta(days=i) for i in range((last-start).days+1)]
    else:
        dates = []
    if not display_from:
        def date_of(stamp):
            return instant(stamp).date()
    def kickoff_chip(stamp):
        if not display_from:
            return ''
        time = instant(stamp).astimezone(ET).strftime('%H:%M')
        return f'<span class="kickoff-time" title="Kickoff Eastern time">{time}</span>'
    by_day = {}
    for r in rows:
        day = date_of(r['kickoff'])
        by_day.setdefault((r['team_id'],day),[]).append(('PL',r))
    for t in payload['teams']:
        for e in known:
            if t.get('short_name') not in e.get('team_codes',[]):
                continue
            day = date_of(e['start_utc'])
            if day in dates and (day >= first or e['type'] not in ('BREAK', 'INTERNATIONAL')):
                by_day.setdefault((t['id'],day),[]).append((e['type'],e))
    if kind=='calendar':
        dates = [d for d in dates if any(k[1]==d for k in by_day)]
    is_calendar = kind == 'calendar'
    date_count = max(1, len(dates) + bool(undated))
    # Compact club and average tracks fund the lead-in columns without lowering the date typography.
    base_count = max(1, sum(d >= first for d in dates) + bool(undated)) if dates else 1
    header = '<thead><tr><th class="team"># / CLUB</th>' if is_calendar else '<thead><tr><th class="team">RANK / CLUB / '+str(len(payload['teams']))+'</th>'
    for d in dates:
        gws = sorted({r['gameweek'] for r in rows if date_of(r['kickoff']) == d})
        if gws:
            label = ' / '.join(f'GW{gw}' for gw in gws)
        elif is_calendar:
            scheduled = {kind for (_, day), items in by_day.items() if day == d for kind, _ in items}
            label = 'CUP' if scheduled - {'BREAK','INTERNATIONAL'} else 'INT' if 'INTERNATIONAL' in scheduled else 'BREAK'
        else:
            label = 'CUP/EUR'
        phase = ' class="lead-in"' if is_calendar and d < first else ''
        header += f'<th scope="col"{phase}><span class="fixture-date">{d:%d.%m}</span><br>{label}</th>' if not display_from else f'<th scope="col"{phase} title="{d:%d %B %Y} ET"><span class="fixture-date">{d:%d.%m}</span><br>{label}</th>'
    if undated:
        header += '<th scope="col" class="pending-heading">DATE<br>PENDING</th>'
    elif not dates:
        header += '<th scope="col">NO DATED<br>FIXTURES</th>'
    if is_calendar:
        header += '<th scope="col" class="calendar-average" title="Mean FDR of dated Premier League fixtures shown; cup fixtures excluded">AVG<br>FDR</th>'
    averages = {}
    for row in rows:
        value = rating(row, mode)
        if value is not None:
            averages.setdefault(row['team_id'], []).append(value)
    averages = {team_id: mean(values) for team_id, values in averages.items()}
    roster = sorted(payload['teams'], key=lambda t: (averages.get(t['id'], float('inf')), t['name']))
    body=[]
    for rank,t in enumerate(roster if is_calendar else ordered_teams(payload,weeks,'rolling',mode),1):
        badge=assets['badges'].get(str(t['id']))
        logo=f'<img src="{badge}" alt="">' if badge else ''
        name=html.escape(t['name'])
        avg = averages.get(t['id'])
        line=f'<tr data-team="{t["id"]}" data-name="{html.escape(t["name"],quote=True)}" data-fdr="{99 if avg is None else avg}" data-goals="0" data-cs="0"><th class="team" scope="row"><span class="rank">{rank:02d}</span>{logo}<span>{name}</span></th>'
        matchdays=sorted(d for d in dates if any(k not in ('INTERNATIONAL','BREAK') for k,r in by_day.get((t['id'],d),[])))
        for d in dates:
            items=by_day.get((t['id'],d),[])
            if items:
                content=[]
                for k,r in items:
                    if k=='PL':
                        value=rating(r,mode)
                        if kind == 'calendar':
                            rest = r.get('rest_days')
                            rest_basis = r.get('rest_basis') or 'coverage incomplete'
                            note = html.escape(f'{rest:.2f} days between listed club kickoffs · {rest_basis}', quote=True) if rest is not None else 'Previous kickoff interval unavailable'
                            value_text = (f'{int(rest * 24)}h' if r.get('short_rest') else f'{rest:.1f}d') if rest is not None else ''
                            gap = (f'<span class="rest-gap{" short" if r.get("short_rest") else ""}" '
                                   f'title="{note}">{value_text}</span>') if value_text else ''
                            content.append(
                                f'<span class="day-card pl-card {metric_band("fdr",value)}" title="{note}" data-tip="{note}">'
                                f'<b>{html.escape(r["opponent"])}[{html.escape(r["venue"])}]</b>'
                                f'<span class="calendar-fdr-line"><strong>{metric_text("fdr",value)}</strong>{gap}</span>'
                                f'<span class="day-metrics"><span class="{metric_band("goals",r["projected_goals"])}">'
                                f'{metric_text("goals",r["projected_goals"])}</span>'
                                f'<span class="{metric_band("cs",r["cs_probability"])}">'
                                f'{metric_text("cs",r["cs_probability"])}</span></span>{kickoff_chip(r["kickoff"])}</span>'
                            )
                        else:
                            content.append(f'<span class="day-card {metric_band("fdr",value)}">{html.escape(r["opponent"])} [{html.escape(r["venue"])}]<br>{metric_text("fdr",value)}</span>')
                    else:
                        label = competition_label(k, r)
                        # Prefer provider-supplied three-letter opponent code. If absent,
                        # use a deterministic visible abbreviation; full identity in tooltip.
                        opponent = str(r.get('opponent') or '').strip()
                        code = str(r.get('opponent_code') or '').strip().upper()
                        if len(code)!=3 or not code.isalnum():
                            code = ''.join(c for c in opponent.upper() if c.isalnum())[:3] or 'TBC'
                        venue = r.get('venue')
                        provenance = ' · previously listed kickoff; result not verified' if r.get('retained_listing') else ''
                        tip = html.escape(f'{k} · {opponent or "TBC"} · {r["start_utc"]} · {r["source"]}{provenance}',quote=True)
                        matchup = html.escape(code + (f' [{venue}]' if venue in ('H','A','N') else ''))
                        if kind == 'calendar':
                            matchup = html.escape(code + (f'[{venue}]' if venue in ('H','A','N') else ''))
                        if k == 'BREAK':
                            content.append(f'<span class="day-card event break-label" data-type="BREAK" title="{tip}">BRK</span>')
                        elif kind == 'calendar':
                            mark = '' if k in ('INTERNATIONAL', 'CHAMPIONSHIP') else CUP_ICON
                            content.append(
                                f'<span class="day-card event" data-type="{html.escape(k,quote=True)}" '
                                f'data-competition="{label}" title="{tip}" data-tip="{tip}"><b class="cup-matchup">{matchup}</b>'
                                f'<span class="cup-badge">{mark}<span class="cup-label">{label}</span></span>{kickoff_chip(r["start_utc"])}</span>'
                            )
                        else:
                            content.append(f'<span class="day-card event" data-type="{html.escape(k,quote=True)}" data-competition="{label}" title="{tip}">{matchup}<br><span class="cup-label">{label}</span></span>')
                line+=f'<td class="day" data-games="{len(content)}">'+''.join(content)+'</td>'
            elif kind=='timeline':
                before=[m for m in matchdays if m<d];after=[m for m in matchdays if m>d]
                if before and after:
                    gap=(min(after)-max(before)).days
                    band='rest5' if gap>=5 else 'rest4' if gap>=4 else 'rest3' if gap>=3 else 'rest2'
                    line+=f'<td class="day recovery {band}" title="KNOWN MATCH-DATE INTERVAL: {gap} DAYS">{gap}D</td>'
                else:
                    line+='<td class="day blank">—</td>'
            else:
                # An empty date shows no listed fixture, without promising no cup match or rest.
                if display_from:
                    from datetime import datetime, time
                    day_start = datetime.combine(d, time.min, tzinfo=ET)
                    day_end = datetime.combine(d + timedelta(days=1), time.min, tzinfo=ET)
                else:
                    day_start = instant(d.isoformat() + 'T00:00:00Z')
                    day_end = day_start + timedelta(days=1)
                covered = any(c.get('team_code') == t.get('short_name')
                              and instant(c['from_utc']) <= day_start
                              and instant(c['through_utc']) >= day_end
                              for c in payload.get('supplemental_schedule',{}).get('complete_club_coverage',[]))
                detail = ('Verified schedule coverage: no match listed' if covered
                          else 'No fixture listed for this date; other competitions may be incomplete')
                line += empty_fixture_cell(detail, track='day')
        if undated:
            pending = undated.get(t['id'], [])
            if pending:
                detail = 'Kickoff date pending: ' + ', '.join(
                    f"GW{r['gameweek']} vs {r['opponent']}" for r in pending
                )
                detail = html.escape(detail, quote=True)
                line += f'<td class="day pending-date" title="{detail}" aria-label="{detail}">TBD</td>'
            else:
                line += empty_fixture_cell('No known fixture awaiting a date', track='day')
        elif not dates:
            line += empty_fixture_cell('No dated fixture available in this view', track='day')
        if is_calendar:
            if avg is None:
                line += empty_fixture_cell('No dated Premier League fixtures with FDR', track='calendar-average')
            else:
                line += f'<td class="calendar-average {metric_band("fdr",avg)}">{metric_text("fdr",avg)}</td>'
        body.append(line+'</tr>')
    tracks = ('<colgroup><col class="calendar-club-track">' + '<col>' * date_count
              + '<col class="calendar-avg-track"></colgroup>') if is_calendar else ''
    return (f'<table class="date-grid" style="--date-count:{date_count};--base-date-count:{base_count}">'
            + tracks + header + '</tr></thead><tbody>' + ''.join(body) + '</tbody></table>')


def page(payload: dict, weeks: list[int], assets: dict, config: dict, *, kind: str = 'rolling', capture: bool = False, title: str = '', width: int | None = None, height: int | None = None) -> str:
    """Use one design system in full HTML and sharp, fixed-aspect exports."""
    stamp=payload.get('generated_at_utc',payload['as_of_utc'])[:19].replace('T',' ')
    period=(f'GW{weeks[0]}' if len(weeks)==1 else f'GW{weeks[0]}–{weeks[-1]}') if weeks else 'SEASON COMPLETE'
    footer=''.join(f'<span><svg viewBox="0 0 24 24" aria-label="{key}">{SOCIAL_MARKS[key]}</svg>{html.escape(value)}</span>' for key,value in config['socials'].items())
    css=Path(__file__).with_name('style.css').read_text()
    css+=f':root{{--body:{config["body_font_px"]}px;--canvas-w:{width or config["width"]}px;--canvas-h:{height or config["height"]}px}}'
    if kind=='season':css+=':root{--fixture-width:84px}'
    # Calendar ranks are computed only from dated PL fixtures, never cup matches.
    modes = (['overall'] if capture or kind in ('cs','goals','timeline') else
             ['overall','attack','defence'] if kind == 'calendar' and payload.get('display_next_matches') else
             ['overall'] if kind == 'calendar' else ['overall','attack','defence','official'])
    labels = {'overall':'VORTEX overall','attack':'Attack','defence':'Defence','official':'Official FPL'}
    controls = ''
    if len(modes) > 1:
        buttons = ''.join(f'<button data-mode="{m}" aria-pressed="{str(m=="overall").lower()}">{labels[m]}</button>' for m in modes)
        options = '<option value="fdr">Easiest first</option>'
        if kind != 'calendar':
            options += '<option value="goals">Most projected goals</option><option value="cs">Highest CS odds</option>'
        options += '<option value="name">Club name</option>'
        controls = '<nav aria-label="Table controls">'+buttons+'<label>Team <input id="team-filter" placeholder="Filter clubs"></label><label>Sort <select id="sort">'+options+'</select></label></nav>'
    grid=''.join(f'<section data-panel="{mode}" {"hidden" if mode!="overall" else ""}>'+table(payload,weeks,assets,config,kind,mode)+'</section>' for mode in modes)
    odds=payload.get('odds_updated_utc');odds='Odds updated '+odds[:19].replace('T',' ')+' UTC' if odds else 'ODDS UNAVAILABLE · MODEL ONLY'
    context=('RANKED BY REMAINING FIXTURES · HISTORICAL FORECASTS RECONSTRUCTED · FT AVAILABLE IN TOOLTIP' if kind=='season' else '20 CLUBS / RANKED BY AVERAGE FDR / GOALS SUMMED · FDR & CS PER FIXTURE' if kind=='rolling' else html.escape(payload.get('schedule_status','PL-only: supplemental fixtures unavailable')) if kind in ('schedule','calendar','timeline') else '8-GW HORIZON · PER-FIXTURE MODEL ESTIMATES · ALL CLUBS')
    keys = [('green','FDR 1.0–2.6 / GOALS &gt;1.50 / CS &gt;40%'), ('cyan','FDR 2.7–3.5 / GOALS 1.10–1.50 / CS 29–40%'), ('grey','FDR 3.6–4.0 / GOALS 0.61–1.00 / CS 16–28%'), ('red','FDR 4.1–5.0 / GOALS 0–0.60 / CS 0–15%'), ('empty-fixture','— NO FIXTURE LISTED'), ('unknown','UNKNOWN METRIC')]
    if kind == 'season' or kind not in ('rolling','season','calendar','rotation'):
        keys = [(colour,label.split(' / GOALS')[0]) for colour,label in keys]
    legend = ''.join(f'<span class="key {colour}">{label}</span>' for colour,label in keys)
    if kind == 'favourable':
        legend += '<span class="key unknown">OTHER FIXTURES / UNKNOWN</span>'
    if kind in ('schedule','calendar','timeline'):
        legend += ''.join(f'<span class="key event" data-type="{event}">{label}</span>' for event,label in [('EUROPE','EUR · EUROPE'),('FA_CUP','FAC · FA CUP'),('LEAGUE_CUP','EFL · LEAGUE CUP'),('CHAMPIONSHIP','CHP · CHAMPIONSHIP'),('INTERNATIONAL','INT · INTERNATIONAL'),('BREAK','BRK · BREAK')])
        if kind == 'calendar':
            legend += ''.join(f'<span class="key event" data-competition="{code}">{code} · {name}</span>' for code,name in [('UCL','CHAMPIONS LEAGUE'),('UEL','EUROPA LEAGUE'),('UEC','CONFERENCE LEAGUE'),('CWC','CLUB WORLD CUP'),('FCS','COMMUNITY SHIELD')])
        else:
            legend += '<span class="key risk">&lt;3D CONGESTION</span>'
    if kind=='timeline':
        legend += '<span class="key rest5">5+ DAYS</span><span class="key rest4">4 DAYS</span><span class="key rest3">3 DAYS</span><span class="key rest2">UNDER 3 DAYS</span>'
    if kind in ('calendar','timeline'):
        context += ' · KNOWN MATCHES ONLY; NON-PL FDR NOT ESTIMATED'
    if payload.get('display_from'):
        context += ' · FROM ' + html.escape(payload['display_from'][:10]) + ' ET'
        if kind == 'calendar':
            context += ' · NEXT SIX KNOWN DATED CLUB MATCHES PER TEAM'
    if kind=='calendar':
        context += ' · — = NO FIXTURE LISTED · TBD = KNOWN FIXTURE, DATE PENDING'
    if kind=='calendar':
        odds = 'PALE YELLOW = NON-PL EVENTS · RED REST CHIP = UNDER 72H'
    background = assets.get('background')
    if background:
        css += ':root{--approved-template:url("' + background + '")}'
    canvas_class = (' competition-six' if kind=='calendar' and payload.get('display_next_matches') else '') + (' full-season' if kind=='season' and (len(weeks)>15 or payload.get('display_next_matches')) else '') + (' wide' if (width or config['width'])>1920 else '')
    if payload.get('pl_six_view'):
        canvas_class += ' pl-six'
    if background:
        canvas_class += ' approved-template'
    state='STALE INPUTS · ' if payload.get('stale') else ''
    definitions_text = ('MODEL ESTIMATES · H/A = HOME/AWAY · TOTAL GOALS COLOUR BASED ON PER-FIXTURE AVERAGE · GOALS 1.01–1.09 GREY' if kind=='rolling' else 'FDR ONLY · H/A = HOME/AWAY · SEASON AVG EXCLUDES PLAYED FIXTURES' if kind=='season' else 'AVG FDR = DATED PL FIXTURES ONLY · h/d = HOURS/DAYS SINCE PREVIOUS LISTED CLUB KICKOFF; COVERAGE MAY BE INCOMPLETE · UTC DATES' if kind=='calendar' else 'H HOME / A AWAY / N NEUTRAL · PL: OPPONENT / FDR / GOALS / CS% · NON-PL: VERIFIED COMPETITION ONLY · UTC DATES')
    if kind == 'calendar' and payload.get('display_from'):
        definitions_text = 'GOALS | CS% · ET DATE / KICKOFF · REST h/d (* INCOMPLETE COVERAGE) · NON-PL FORECASTS UNAVAILABLE'
    if payload.get('pl_six_view'):
        context = f'{period} · PREMIER LEAGUE ONLY · NEXT SIX OFFICIAL DEADLINES · BLANKS / DOUBLES RETAINED · EXPECTED CS = SUM OF CS PROBABILITIES · [LOW–HIGH] 80% GOAL OUTCOME RANGE'
    if payload.get('rotation_view'):
        context = f'{period} · NEXT EIGHT DATED PL MATCHES PER CLUB · SORTED BY AVERAGE FDR'
    elif kind == 'season' and payload.get('display_next_matches'):
        context = f'{period} · NEXT SIX DATED PL MATCHES PER CLUB · SORTED BY AVERAGE FDR'
    if kind == 'rotation':
        definitions_text = 'REST = KICKOFF INTERVAL · * INCOMPLETE COMPETITION COVERAGE · SHORT REST <72H IS A RISK FLAG, NOT A LINEUP FORECAST'
        context = f'{period} · SORTED BY AVERAGE FDR · NEXT OFFICIAL DEADLINE'
    if kind == 'rotation':
        legend += '<span class="key risk">SHORT REST &lt;72H</span>'
    title_text = html.escape(title)
    season_name = payload['season']
    start_year, sep, end_year = season_name.partition('-')
    if sep and len(start_year) == 4 and start_year.isascii() and start_year.isdigit() and end_year == str(int(start_year) + 1)[-2:]:
        season_name = f'{start_year}/{int(start_year) + 1}'
    season = html.escape(season_name)
    if payload.get('elite_note') and payload.get('preview_gw') is not None:
        season += f' · GW{int(payload["preview_gw"])}'
    if background:
        first, _, accent = title.partition(' ')
        heading = html.escape(first) + (f' <em>{html.escape(accent)}</em>' if accent else '')
        header = f'<header aria-label="FPL VORTEX and Premier League"><div><h1>{heading}</h1><p class="season-sub">{season}</p></div></header>'
    else:
        header = f'<header><img class="vortex-logo" src="{assets.get("vortex", "")}" alt="FPL VORTEX"><div><h1>{title_text}</h1><p class="season-sub">{season}</p></div><img class="epl-logo" src="{assets.get("epl", "")}" alt="Premier League"></header>'
    if payload.get('elite_note'):
        from .elite_note import note_lines
        first_note, second_note = note_lines(payload, 'rotation' if payload.get('rotation_view') else kind)
        elite = '<div class="elite-note" title="'+html.escape(definitions_text,quote=True)+'"><div>'+html.escape(first_note)+'</div><div>'+html.escape(second_note)+'</div></div>'
    else:
        elite = f'<div class="definitions">{definitions_text}</div>'
    context = (f'<div class="context"><span>{context}</span><span>{html.escape(odds)} · '
               f'{state}Updated <time class="edition-date">{html.escape(stamp[:10])}</time> '
               f'<time class="edition-time">{html.escape(stamp[11:])} UTC</time></span></div>')
    grid_block = f'<div class="scroll" tabindex="0" aria-label="{title_text} fixture table">{grid}</div>'
    board_content = grid_block + context if capture else context + grid_block
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FPL VORTEX {title_text} {period}</title><style>{css}</style><body class="{'capture' if capture else ''}"><main class="sheet {kind}{canvas_class}">{header}{controls}{board_content}<p id="empty-filter" hidden>No clubs match this filter.</p><div class="legend">{legend}</div>{elite}<footer>{footer}<small>{payload['model_version']} · {config['export_version']}</small></footer></main><dialog id="tooltip"><p></p><button id="close-tip">Close</button></dialog><script>{Path(__file__).with_name('table.js').read_text()}</script></body></html>'''


def caption(payload: dict, weeks: list[int], title: str, config: dict) -> str:
    """A decision-focused caption for the actual displayed horizon; exactly three SEO tags."""
    period = (f'GW{weeks[0]}' if len(weeks)==1 else f'GW{weeks[0]}–{weeks[-1]}') if weeks else 'Season complete'
    preview = payload.get('preview_gw')
    label = f'GW{preview}' if preview is not None and title == 'Season fixture edge' else period
    hooks = {
        'Season fixture edge': 'Plan ahead, not just for the next deadline. Map fixture swings before committing transfers or a Wildcard.',
        'Rotation fixture edge': 'Build a squad that works beyond one gameweek. Target the stronger fixture runs and plan your bench around projected returns.',
        'All-competition intelligence': 'Look beyond the league schedule. Track recovery windows and upcoming matches to assess rotation risk before locking transfers.',
        'Six-gameweek fixture edge': 'Make each transfer work across six deadlines. Compare cumulative projected goals, expected clean sheets and fixture difficulty.',
        'Fixture intelligence': 'Look beyond fixture colours. Compare projected goals and clean-sheet probabilities to sharpen transfer and captaincy decisions.',
    }
    hook = hooks.get(title, 'Compare fixture difficulty and projected returns before committing transfers.')
    from collections import defaultdict
    from math import isfinite
    groups = defaultdict(list)
    for r in payload.get('rows', []):
        if r.get('gameweek') in weeks and not r.get('finished') and not r.get('started'):
            groups[r['team_id']].append(r)
    codes = {t['id']: t['short_name'] for t in payload.get('teams', [])}
    candidates = []
    for tid, rows in groups.items():
        values = [r.get('overall_fdr') for r in rows]
        if tid in codes and values and all(type(v) in (int,float) and isfinite(v) for v in values):
            candidates.append((sum(values)/len(values), codes[tid], len(values)))
    insight = ''
    if candidates and title != 'All-competition intelligence':
        rating, code, count = min(candidates)
        insight = f' {code} leads the displayed future fixtures at {rating:.2f} average FDR ({count} matches).'
    text = f'{label}. {hook}{insight} {config["hashtags"]}'
    if len(text)>config['caption_limit']:
        text = f'{label}. {hook} {config["hashtags"]}'
    if len(text)>config['caption_limit']:
        raise ValueError('Caption exceeds X limit')
    return text


def export(payload: dict, assets: dict, output: Path, config: dict, *, tomorrow_only: bool = False) -> list[dict]:
    """Export every club together on each of the three fixed 8K UHD boards."""
    from .views import definitions
    from playwright.sync_api import sync_playwright
    output.mkdir(parents=True,exist_ok=True)
    old_manifest = json.loads((output/'image_manifest.json').read_text()) if (output/'image_manifest.json').exists() else []
    manifest=[];captions=[];documents={}
    with sync_playwright() as playwright:
        options={'headless':True,'args':['--no-sandbox']}
        if os.getenv('FPL_FDR_CHROMIUM'):options['executable_path']=os.environ['FPL_FDR_CHROMIUM']
        browser=playwright.chromium.launch(**options)
        tab=browser.new_page(device_scale_factor=1)
        views = definitions(payload,config)
        views[0]['title'] = 'Season fixture edge'
        views[1]['title'] = 'Fixture intelligence'
        views[2].update(slug='03-all-competitions',kind='calendar', title='All-competition intelligence')
        if tomorrow_only:
            views.append({'slug':'04-pl-six-gw','kind':'rolling','weeks':[], 'title':'Six-gameweek fixture edge'})
        for view in views:
            slug,kind,weeks,title=view['slug'],view['kind'],view['weeks'],view['title']
            display = payload
            if tomorrow_only:
                from .display_windows import club_fixture_view, rotation_view, competition_view
                if kind == 'season':
                    title = 'Season fixture edge'
                    display, weeks = payload, sorted(payload['gameweeks'])
                elif slug == '04-pl-six-gw':
                    from .display_windows import six_gameweek_view
                    display, weeks = six_gameweek_view(payload)
                elif kind == 'rolling':
                    slug, title = '02-rotation-fdr', 'Rotation fixture edge'
                    display, weeks = rotation_view(payload)
                elif kind == 'calendar':
                    display, weeks = competition_view(payload)
            if tomorrow_only:
                display = {**display, 'elite_note':True}
            document = page(display,weeks,assets,config,kind=kind,title=title)
            if tomorrow_only:
                documents[slug] = document
            else:
                (output/f'{slug}.html').write_text(document, encoding='utf-8')
            width, height = config['full_season_width'], config['full_season_height']
            if (width, height) != (7680, 4320):
                raise ValueError('FPL-FDR image exports require a 7680 × 4320 UHD canvas')
            tab.set_viewport_size({'width':width,'height':height})
            tab.set_content(page(display,weeks,assets,config,kind=kind,title=title,capture=True,width=width,height=height),wait_until='load')
            tab.evaluate('document.fonts.ready')
            if tomorrow_only or kind == 'season':
                # Use measured table geometry; a two-line note must not crowd the rows.
                tab.evaluate("""() => {
                  const sheet=document.querySelector('.sheet'), scroll=sheet.querySelector('.scroll');
                  const table=scroll.querySelector('table');
                  if(!table || !table.tBodies[0].rows.length)return;
                  const n=table.tBodies[0].rows.length;
                  if(sheet.classList.contains('pl-six')){
                    // Use the inner scroll dimensions, not the full canvas or a
                    // percentage table height (which also includes its padding).
                    const w=scroll.clientWidth-16;
                    table.style.width=w+'px';
                    table.style.minWidth='0';
                    table.style.maxWidth=w+'px';
                    table.style.height='auto';
                    table.style.tableLayout='fixed';
                    table.style.borderSpacing='3px';
                    table.parentElement.style.height='auto';
                    const cols=[...table.querySelectorAll('col')];
                    const club=Math.floor(w*.095), summary=Math.floor(w*.032);
                    const metrics=cols.length-5;
                    const cell=Math.floor((w-club-4*summary-(cols.length+2)*3-12)/Math.max(1,metrics));
                    cols.forEach((col,i)=>col.style.width=(i===0?club:i>=cols.length-4?summary:cell)+'px');
                    for(const th of table.tHead.querySelectorAll('th')){
                      th.style.minWidth='0';th.style.width='auto';
                      th.style.whiteSpace='normal';th.style.fontSize='29px';
                      th.style.padding='3px 0';
                    }
                    const head=table.tHead.getBoundingClientRect().height;
                    const row=Math.min(145,Math.floor((scroll.clientHeight-head-(n+4)*3-36)/n));
                    if(row<65)throw new Error('Six-GW table insufficient readable row space');
                    for(const tr of table.tBodies[0].rows){
                      tr.style.height=row+'px';
                      for(const td of tr.cells){
                        td.style.minWidth='0';
                        const cards=[...td.querySelectorAll(':scope > .fixture,:scope > .number')];
                        const h=Math.floor((row-8-2*Math.max(0,cards.length-1))/Math.max(1,cards.length));
                        for(const card of cards){
                          card.style.height=h+'px';card.style.minHeight='0';
                          card.style.padding='0';card.style.fontSize=Math.min(52,Math.floor(h*.52))+'px';
                          for(const label of card.querySelectorAll('b,.fdr-value')){
                            label.style.fontSize=Math.min(43,Math.floor(h*.34))+'px';
                            label.style.lineHeight='1';
                          }
                        }
                        if(td.classList.contains('avg'))td.style.fontSize='43px';
                        if(td.classList.contains('team')){
                          td.style.width='auto';td.style.fontSize='38px';
                        }
                      }
                    }
                    return;
                  }
                  const space=parseFloat(getComputedStyle(table).borderSpacing.split(' ').at(-1))||0;
                  const row=Math.floor((scroll.clientHeight-table.tHead.getBoundingClientRect().height-(n+3)*space-14)/n);
                  if(row>40)sheet.style.setProperty('--fit-row',row+'px');
                  const ctx=document.createElement('canvas').getContext('2d');
                  const elements=table.querySelectorAll('.fixture b,.fdr-value,.season-metrics span,.day-card b,.day-metrics>span,.number,.rotation-rest,.calendar-average');
                  for(const el of elements){
                    const cs=getComputedStyle(el), size=parseFloat(cs.fontSize);
                    if(!Number.isFinite(size)||!size||el.clientWidth<4||el.clientHeight<4)continue;
                    const text=el.textContent.trim();
                    ctx.font=cs.fontWeight+' '+size+'px '+cs.fontFamily;
                    const width=ctx.measureText(text).width;
                    const pad=(parseFloat(cs.paddingLeft)||0)+(parseFloat(cs.paddingRight)||0)+8;
                    const available=el.clientWidth-pad;
                    if(width<=0||available<=0)continue;
                    const ratio=Math.min(1.12,available/width,(el.clientHeight-4)/(size*1.1));
                    if(ratio>1.025)el.style.fontSize=Math.floor(size*ratio)+'px';
                    if(sheet.classList.contains('season') && ratio<.99 && ratio>0)el.style.fontSize=Math.max(15,Math.floor(size*ratio))+'px';
                  }
                  // Cup icons previously used a fixed maximum height, which could
                  // exceed half the measured row once the elite note was added.
                  // Fit both tracks and their contents to the actual card geometry.
                  for(const card of table.querySelectorAll('.day-card.event:not(.break-label)')){
                    const matchup=card.querySelector('.cup-matchup'), badge=card.querySelector('.cup-badge');
                    const label=badge?.querySelector('.cup-label'), icon=badge?.querySelector('.cup-icon');
                    if(!matchup || !label)continue;
                    const clock=card.querySelector('.kickoff-time');
                    const tracks=clock?3:2;
                    card.style.gridTemplate='repeat('+tracks+',minmax(0,1fr)) / minmax(0,1fr)';
                    matchup.style.padding='0';
                    matchup.style.minWidth='0';
                    badge.style.minWidth='0';
                    badge.style.minHeight='0';
                    badge.style.gap='4px';
                    const w=card.clientWidth, h=card.clientHeight/tracks;
                    const iconSize=icon ? Math.floor(Math.min(h-4,w*.25,76)) : 0;
                    if(icon){
                      icon.style.width=iconSize+'px';
                      icon.style.height=iconSize+'px';
                    }
                    const fit=(el,width,height)=>{
                      const cs=getComputedStyle(el), size=parseFloat(cs.fontSize);
                      ctx.font=cs.fontWeight+' '+size+'px '+cs.fontFamily;
                      const measured=ctx.measureText(el.textContent.trim()).width;
                      if(!measured || !size)return;
                      const fitted=Math.floor(Math.min(size,size*(width-6)/measured,(height-4)/1.12));
                      if(fitted<12)throw new Error('Calendar event label cannot fit at readable size');
                      el.style.fontSize=fitted+'px';
                      el.style.lineHeight='1';
                    };
                    fit(matchup,w,h);
                    fit(label,w-iconSize-(icon?4:0),h);
                    if(clock)fit(clock,w,h);
                  }
                  for(const el of table.querySelectorAll('.pl-card .kickoff-time')){
                    const cs=getComputedStyle(el),size=parseFloat(cs.fontSize);
                    ctx.font=cs.fontWeight+' '+size+'px '+cs.fontFamily;
                    const width=ctx.measureText(el.textContent.trim()).width;
                    if(width>0)el.style.fontSize=Math.max(12,Math.floor(Math.min(size,size*(el.clientWidth-4)/width,(el.clientHeight-2)/1.08)))+'px';
                  }
                }""")
            overflow = tab.evaluate("""() => [...document.querySelectorAll(
                '.sheet,.scroll,.team,.fixture,.number,.day-card,.rotation-rest,header>div,.legend,.context,.elite-note,.elite-note>div'
            )].filter(e => e.scrollHeight > e.clientHeight + 2 || e.scrollWidth > e.clientWidth + 2)
               .map(e => e.tagName + '.' + e.className + ' [' + e.scrollWidth + 'x' + e.scrollHeight + ' vs ' + e.clientWidth + 'x' + e.clientHeight + ']').slice(0, 5)""")
            if overflow:
                raise ValueError(f'Full-club image content overflow: {slug}: {", ".join(overflow)}')
            count=tab.locator('tbody tr[data-team]').count()
            if weeks and count != len(payload['teams']):
                raise ValueError(f'Club coverage failure: {slug}: {count}')
            tab.screenshot(path=str(output/f'{slug}.png'), animations='disabled')
            text=caption(display,weeks,title,config)
            (output/f'{slug}-caption.txt').write_text(text)
            if not tomorrow_only:
                (output/f'{slug}-hashtags.txt').write_text(config['hashtags'])
            captions.append({'image':slug+'.png','caption':text,'hashtags':config['hashtags']})
            manifest.append({'file':slug+'.png','view':kind,'width':width,'height':height,'weeks':weeks,'team_ids':[t['id'] for t in payload['teams']]})
        if tomorrow_only:
            from .market_board import MARKET_CANVAS, MARKET_HASHTAGS, SLUG, page as market_page, caption as market_caption
            data = payload.get('market_intelligence')
            if data is None:
                # Presentation fixtures without market evidence stay unavailable.
                from .market_board import build as market_build
                from .config import load
                data = market_build(payload['teams'],payload.get('events',[]),[],{},
                    instant(payload.get('prediction_as_of_utc') or payload['as_of_utc']),load())
            documents[SLUG] = market_page(data,payload['teams'],assets,config)
            market_width, market_height = MARKET_CANVAS
            tab.set_viewport_size({'width':market_width,'height':market_height})
            tab.set_content(market_page(data,payload['teams'],assets,config,capture=True),wait_until='load')
            tab.evaluate('document.fonts.ready')
            overflow = tab.evaluate("""() => [...document.querySelectorAll('.market-board,.market-grid,.market-block,.market-block th,.market-block td,.market-note')].filter(e=>e.scrollWidth>e.clientWidth+2||e.scrollHeight>e.clientHeight+2).map(e=>e.tagName+'.'+e.className).slice(0,5)""")
            if overflow or tab.locator('[data-market-team]').count()!=len(payload['teams']) or tab.locator('[data-market-match]').count()!=len(data['matches']):
                raise ValueError(f'Market board coverage/layout failure: {overflow}')
            tab.screenshot(path=str(output/f'{SLUG}.png'),animations='disabled')
            text=market_caption(data,config)
            (output/f'{SLUG}-caption.txt').write_text(text)
            captions.append({'image':SLUG+'.png','caption':text,'hashtags':MARKET_HASHTAGS})
            manifest.append({'file':SLUG+'.png','view':'market-only','width':market_width,'height':market_height,
                             'weeks':[data['gameweek']] if data['gameweek'] else [],'team_ids':[t['id'] for t in payload['teams']]})
            from .fixture_swing import VIEWS as SWING_VIEWS, view as swing_view, page as swing_page, caption as swing_caption
            for spec in SWING_VIEWS:
                data=swing_view(payload,spec)
                slug=data['slug']
                documents[slug]=swing_page(data,assets)
                tab.set_viewport_size({'width':7680,'height':4320})
                tab.set_content(swing_page(data,assets,capture=True),wait_until='load')
                tab.evaluate('document.fonts.ready')
                # Fit the variable number of real qualifying teams, never truncate.
                tab.evaluate("""() => {
                    const b=document.querySelector('.swing-print'),s=b.querySelector('.swing-scroll');
                    const h=b.querySelector('header'),f=b.querySelector('footer');
                    const cs=getComputedStyle(b),gap=parseFloat(cs.gap);
                    const available=b.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom)-h.offsetHeight-f.offsetHeight-2*gap-12;
                    if(s.scrollHeight>available){
                        const ratio=Math.min(1,available/s.scrollHeight);
                        if(ratio<.68)throw new Error('Fixture swing board exceeds readable size');
                        s.style.zoom=String(ratio);s.style.width=(100/ratio)+'%';
                    }
                }""")
                bounds=tab.evaluate("""() => {
                    const b=document.querySelector('.swing-print').getBoundingClientRect();
                    const f=document.querySelector('.swing-print footer').getBoundingClientRect();
                    const rows=[...document.querySelectorAll('.swing-grid tbody tr')];
                    return f.bottom<=b.bottom+1 && rows.every(r=>r.getBoundingClientRect().bottom<=f.top+1);
                }""")
                if not bounds or tab.locator('[data-swing-club]').count()!=len(payload['teams']) or tab.locator('[data-swing-target]').count()!=len(data['targets']):
                    raise ValueError('Fixture swing native board layout or coverage mismatch: '+slug)
                tab.screenshot(path=str(output/f'{slug}.png'),animations='disabled')
                text=swing_caption(data,config)
                (output/f'{slug}-caption.txt').write_text(text,encoding='utf-8')
                captions.append({'image':slug+'.png','caption':text,'hashtags':config['hashtags']})
                manifest.append({'file':slug+'.png','view':'fixture-swing','width':7680,'height':4320,
                                 'weeks':list(range(data['first'],data['last']+1)),
                                 'team_ids':[t['id'] for t in payload['teams']]})
        browser.close()
    if tomorrow_only:
        from .dashboard import DASHBOARD_NAME, build as build_dashboard
        from .display_windows import STEMS
        (output/DASHBOARD_NAME).write_text(build_dashboard(documents,output,
            {Path(c['image']).stem:c['caption'] for c in captions}),encoding='utf-8')
        for stem in STEMS:
            (output/(stem+'.html')).unlink(missing_ok=True)
    with (output/'captions.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=['image','caption','hashtags']);writer.writeheader();writer.writerows(captions)
    keep={r['file'] for r in manifest}
    for name in ('03-rolling-schedule','04-favourable-runs','05-projected-goals','06-clean-sheet-odds','07-all-competition','08-recovery-timeline','01-next-8-fdr','02-next-8-goals','03-next-8-clean-sheets'):
        for suffix in ('.html','.png','-caption.txt','-hashtags.txt'):
            (output/(name+suffix)).unlink(missing_ok=True)
    if tomorrow_only:
        for suffix in ('.html','.png','-caption.txt','-hashtags.txt'):
            (output/('02-rolling-8'+suffix)).unlink(missing_ok=True)
        for board in manifest:
            (output/(Path(board['file']).stem+'-hashtags.txt')).unlink(missing_ok=True)
    for old in old_manifest:
        name=old['file']
        if name not in keep and Path(name).name==name and name.endswith('.png'):
            for suffix in ('.png','-caption.txt','-hashtags.txt'):
                (output/(name[:-4]+suffix)).unlink(missing_ok=True)
    (output/'image_manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest
