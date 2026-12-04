"""One HTML renderer for interactive sheets and exact 1920×1080 PNG exports."""
from __future__ import annotations

import csv
import html
import json
import os
from pathlib import Path
from statistics import mean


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


def table(payload: dict, weeks: list[int], assets: dict, config: dict, overview: bool = False, mode: str = "overall") -> str:
    """Stable team IDs keep logos, data and explanatory text together after sorting."""
    teams = payload["teams"]
    all_rows = [r for r in payload["rows"] if r["gameweek"] in weeks]
    grouped = {t["id"]: [r for r in all_rows if r["team_id"] == t["id"]] for t in teams}
    ordered = sorted(teams, key=lambda t: (aggregate(grouped[t["id"]], weeks, mode)["fdr"] is None, aggregate(grouped[t["id"]], weeks, mode)["fdr"] or 0, t["name"]))
    span = 1 if overview else 3
    compact = overview and len(weeks) > config["detail_gameweeks_per_image"] * 2
    if compact:
        header = '<thead><tr><th class="team">CLUB / GW</th>' + ''.join(f'<th>{w}</th>' for w in weeks) + '<th class="avg">AVG<br><small>FDR / goals / CS</small></th></tr></thead><tbody>'
    else:
        header = '<thead><tr><th rowspan="2" class="team">CLUB</th>' + ''.join(f'<th colspan="{span}">GW{w}</th>' for w in weeks) + '<th rowspan="2" class="avg">AVG<br><small>FDR / goals / CS</small></th></tr><tr>'
        header += ''.join('<th>FDR</th>' if overview else '<th>FDR</th><th>Proj Goals</th><th>CS Odds</th>' for _ in weeks) + '</tr></thead><tbody>'
    body = []
    for team in ordered:
        image = assets["badges"].get(str(team["id"]))
        logo = f'<img src="{image}" alt="">' if image else f'<span class="crest">{html.escape(team["short_name"])}</span>'
        line = f'<tr data-team="{team["id"]}"><th scope="row" class="team">{logo}<span>{html.escape(team["name"])}</span></th>'
        for week in weeks:
            fixtures = sorted([r for r in grouped[team["id"]] if r["gameweek"] == week], key=lambda r: r["kickoff"] or "")
            swing = payload.get("swings", {}).get(f"{team['id']}:{week}", {}).get("direction", "")
            if not fixtures:
                line += f'<td colspan="{span}" class="blank" title="No official event-assigned fixture. Unassigned fixtures can change this.">BLANK</td>'
                continue
            if overview and len(fixtures) > 1:
                rating = mean(r[mode + '_fdr'] for r in fixtures)
                hard = ' hard' if rating >= config['hard_band'] else ''
                tooltip = '; '.join(f"{r['opponent']}[{r['venue']}] {r[mode+'_fdr']:g}" for r in fixtures)
                line += f'<td class="metric" data-swing="{swing}"><div class="fixture{hard}" title="{html.escape(tooltip,quote=True)}">' + ('' if compact else '<b>DOUBLE</b>') + f'<span>{rating:g}<sup>D</sup></span></div></td>'
                continue
            cells = [[], [], []]
            for r in fixtures:
                rating = r[mode + "_fdr"]
                title = f"{r['opponent']} [{r['venue']}] | attack FDR {r['attack_fdr']}, defence FDR {r['defence_fdr']} | xG {r['projected_goals']:.2f}–{r['projected_goals_against']:.2f} | W/D/L {r['win_probability']:.0%}/{r['draw_probability']:.0%}/{r['loss_probability']:.0%} | {r['status']} | market weight {r['market_weight']:.1%}"
                hard = " hard" if rating >= config["hard_band"] else ""
                label = f"{r['opponent']}[{r['venue']}]"
                cells[0].append(f'<div class="fixture{hard}" tabindex="0" title="{html.escape(title, quote=True)}">' + ('' if overview and len(weeks) > config["detail_gameweeks_per_image"] * 2 else f'<b>{html.escape(label)}</b>') + f'<span>{rating:g}</span></div>')
                cells[1].append(f'<div class="fixture">{r["projected_goals"]:.2f}</div>')
                cells[2].append(f'<div class="fixture">{r["cs_probability"]:.0%}</div>')
            for i in range(span):
                line += f'<td class="metric" data-swing="{swing}">' + ''.join(cells[i])
                if len(fixtures) > 1 and not overview:
                    if i == 1:
                        line += f'<small>Σ {sum(r["projected_goals"] for r in fixtures):.2f}</small>'
                    elif i == 2:
                        import math
                        line += f'<small>Any {1 - math.prod(1-r["cs_probability"] for r in fixtures):.0%}*</small>'
                line += '</td>'
        avg = aggregate(grouped[team["id"]], weeks, mode)
        line += '<td class="avg">' + (f'<strong>{avg["fdr"]:.2f}</strong><span>{avg["goals"]:.2f} / {avg["cs"]:.0%}</span>' if avg["fdr"] is not None else '—') + '</td></tr>'
        body.append(line)
    return '<table>' + header + ''.join(body) + '</tbody></table>'


def page(payload: dict, weeks: list[int], assets: dict, config: dict, *, overview: bool = False, capture: bool = False) -> str:
    """Responsive full grid or fixed-size image page; font tokens remain identical."""
    title = f"GW{weeks[0]}–{weeks[-1]}"
    stamp = payload["as_of_utc"][:19].replace('T', ' ')
    footer = ''.join(f'<span><svg viewBox="0 0 24 24" aria-label="{key}">{SOCIAL_MARKS[key]}</svg>{html.escape(value)}</span>' for key, value in config["socials"].items())
    css = Path(__file__).with_name('style.css').read_text()
    css += f':root{{--body:{config["body_font_px"]}px;--night:{config["background"]};--text:{config["text"]};--red:{config["hard_cell"]};--cyan:{config["accent"]}}}'
    rendered = {mode: table(payload, weeks, assets, config, overview, mode) for mode in ("overall", "attack", "defence")}
    controls = '' if capture else '<nav aria-label="FDR mode"><button data-mode="overall" aria-pressed="true">Overall</button><button data-mode="attack" aria-pressed="false">Attack</button><button data-mode="defence" aria-pressed="false">Defence</button><label>Team <input id="team-filter" placeholder="Filter clubs" aria-label="Filter clubs"></label></nav>'
    grid = ''.join(f'<section data-panel="{mode}" {"hidden" if mode != "overall" else ""}>{value}</section>' for mode, value in rendered.items())
    qualifier = 'Overview: fixture difficulty only; three-column detail images accompany this sheet.' if overview else 'Separate attack / defence available in HTML. Forecasts are estimates.'
    status = ('SAVED SNAPSHOT / ' if payload.get('execution_mode') == 'saved-snapshot replay' else '') + ('STALE INPUT — ' if payload.get('stale') else '')
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FPL VORTEX {title}</title><style>{css}</style><body class="{'capture' if capture else ''}"><main class="sheet {'overview' if overview else ''}">
<header><img class="vortex-logo" src="{assets['vortex']}" alt="FPL VORTEX"><div><p class="eyebrow">FPL VORTEX / {html.escape(payload['season'])}</p><h1>FIXTURE INTELLIGENCE <em>{title}</em></h1><p>{status}Updated {stamp} UTC · {html.escape(payload['selected_model'])}</p></div><img class="epl-logo" src="{assets['epl']}" alt="Premier League"></header>
{controls}<div class="context">{qualifier} Black: &lt;4 · Red: 4–5 · D: double · Cyan/amber edge: easier/harder swing</div><div class="scroll" tabindex="0" aria-label="Fixture table">{grid}</div>
<div class="definitions">Avg = fixture-average FDR / goals per GW / fixture-average CS. Past cells are reconstructed pre-GW forecasts. Double: stacked fixtures; Σ goals; Any CS assumes conditional independence.</div><footer>{footer}<small>{html.escape(payload['model_version'])} · *Schedule changes automatically with official data</small></footer></main>
<script>document.querySelectorAll('button[data-mode]').forEach(b=>b.onclick=()=>{{document.querySelectorAll('[data-panel]').forEach(p=>p.hidden=p.dataset.panel!==b.dataset.mode);document.querySelectorAll('button[data-mode]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)))}});document.querySelector('#team-filter')?.addEventListener('input',e=>document.querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.querySelector('.team').textContent.toLowerCase().includes(e.target.value.toLowerCase())));</script></body></html>'''


def caption(payload: dict, first: int, last: int, page_number: int | None, config: dict) -> str:
    """Conservative 280-character X captions, including hashtags in the limit."""
    text = f"FPL VORTEX {payload['season']} GW{first}–{last}" + (f" | detail {page_number}" if page_number else "")
    text += ": compare fixture difficulty, projected goals and clean-sheet chances. Plan your Wildcard or Free Hit. Model estimates. " + config["hashtags"]
    if len(text) > config["caption_limit"]:
        raise ValueError("Caption exceeds the configured X character limit")
    return text


def export(payload: dict, assets: dict, output: Path, config: dict) -> list[dict]:
    """Generate five complete HTML views, five overviews, plus readable 16:9 details."""
    from playwright.sync_api import sync_playwright
    output.mkdir(parents=True, exist_ok=True)
    manifest, captions = [], []
    with sync_playwright() as playwright:
        options = {"headless": True, "args": ["--no-sandbox"]}
        if os.getenv("FPL_FDR_CHROMIUM"):
            options["executable_path"] = os.environ["FPL_FDR_CHROMIUM"]
        browser = playwright.chromium.launch(**options)
        tab = browser.new_page(viewport={"width": config["width"], "height": config["height"]}, device_scale_factor=1)
        for first, last in config["ranges"]:
            weeks = [w for w in payload["gameweeks"] if first <= w <= last]
            if not weeks:
                continue
            slug = f"GW{first:02d}-{last:02d}"
            (output / f"{slug}.html").write_text(page(payload, weeks, assets, config))
            groups = [(slug, weeks, True, None)] + [(f"{slug}-detail-{i // config['detail_gameweeks_per_image'] + 1:02d}", weeks[i:i + config['detail_gameweeks_per_image']], False, i // config['detail_gameweeks_per_image'] + 1) for i in range(0, len(weeks), config['detail_gameweeks_per_image'])]
            pending = [(name,window,overview,number,payload) for name,window,overview,number in groups]
            while pending:
                name, window, overview, number, shown = pending.pop(0)
                capture = page(shown, window, assets, config, overview=overview, capture=True)
                tab.set_content(capture, wait_until="load")
                tab.evaluate("document.fonts.ready")
                if tab.locator('.sheet').evaluate('(e)=>e.scrollHeight>1080 || e.scrollWidth>1920') or tab.locator('.scroll').evaluate('(e)=>e.scrollHeight>e.clientHeight+2 || e.scrollWidth>e.clientWidth+2'):
                    if len(shown['teams']) < 2:
                        raise ValueError(f"Image content overflow: {name}")
                    ordered = sorted(shown['teams'],key=lambda team: (aggregate([r for r in shown['rows'] if r['team_id']==team['id'] and r['gameweek'] in window],window)['fdr'] is None,aggregate([r for r in shown['rows'] if r['team_id']==team['id'] and r['gameweek'] in window],window)['fdr'] or 0,team['name']))
                    split = (len(ordered) + 1) // 2
                    pending[0:0] = [(name+'-clubs-1',window,overview,number,{**shown,'teams':ordered[:split]}),(name+'-clubs-2',window,overview,number,{**shown,'teams':ordered[split:]})]
                    continue
                tab.screenshot(path=str(output / f"{name}.png"), full_page=False)
                text = caption(payload, first, last, number, config)
                (output / f"{name}-caption.txt").write_text(text)
                (output / f"{name}-hashtags.txt").write_text(config["hashtags"])
                captions.append({"image": name + '.png', "caption": text, "hashtags": config["hashtags"]})
                manifest.append({"file": name + '.png', "width": config["width"], "height": config["height"], "weeks": window, "overview": overview, "team_ids":[t['id'] for t in shown['teams']]})
        browser.close()
    with (output / 'captions.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['image', 'caption', 'hashtags'])
        writer.writeheader()
        writer.writerows(captions)
    (output / 'image_manifest.json').write_text(json.dumps(manifest, indent=2))
    return manifest
