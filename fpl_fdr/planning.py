"""Tomorrow-onward Premier League presentation only; never mutate canonical forecasts."""
from __future__ import annotations

import html
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from .render import metric_band, metric_text, caption

ET = ZoneInfo("America/New_York")
VIEWS = (
    ("01-next-8-fdr", "FIXTURE DIFFICULTY", "fdr", "overall_fdr"),
    ("02-next-8-goals", "PROJECTED GOALS", "goals", "projected_goals"),
    ("03-next-8-clean-sheets", "CLEAN SHEET PROBABILITY", "cs", "cs_probability"),
)
LABELS = {"fdr": "AVG FDR", "goals": "TOTAL GOALS", "cs": "AVG CS %"}
COLORS = {"green":"#47df81","cyan":"#61d9f1","grey":"#d8dee9","red":"#da265c","unknown":"#8796a8"}


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def tomorrow_window(payload, count=8):
    """Start at midnight tomorrow ET, retaining only future/undated unplayed PL fixtures."""
    stamp = instant(payload.get("generated_at_utc") or payload["as_of_utc"])
    if stamp.tzinfo is None:
        raise ValueError("Forecast generation timestamp must include timezone")
    cutoff = datetime.combine(stamp.astimezone(ET).date() + timedelta(days=1),
                              datetime.min.time(), tzinfo=ET)
    events = {e["id"]: e for e in payload.get("events", [])}
    candidates = [
        r for r in payload["rows"] if not r.get("finished") and not r.get("started")
        and not events.get(r["gameweek"], {}).get("finished")
        and (instant(r["kickoff"]) >= cutoff if r.get("kickoff") else
             bool(events.get(r["gameweek"], {}).get("deadline_time"))
             and instant(events[r["gameweek"]]["deadline_time"]) >= cutoff)
    ]
    # A partially played GW remains visible only for its tomorrow-onward fixtures.
    first = min((r["gameweek"] for r in candidates), default=None)
    weeks = [w for w in sorted(payload["gameweeks"])
             if first is not None and first <= w < first + count]
    return cutoff, weeks, [r for r in candidates if r["gameweek"] in weeks]


def aggregate(rows, metric, field):
    values = [r.get(field) for r in rows if r.get(field) is not None]
    if not values:
        return None
    return sum(values) if metric == "goals" else mean(values)


def page(payload, assets, config, title, metric, field, *, capture=False):
    cutoff, weeks, rows = tomorrow_window(payload, config["rolling_gameweeks"])
    e = lambda v: html.escape(str(v), quote=True)
    stamp = instant(payload["as_of_utc"]).astimezone(ET)
    period = f"GW{weeks[0]}–{weeks[-1]}" if weeks else "SEASON COMPLETE"
    summary = LABELS[metric]
    def sort_value(value):
        return "" if value is None else str(value)
    def heading(label, key):
        return f'<th scope="col" data-sort="{key}" aria-sort="none">{e(label)}</th>'
    parts = ['<table><colgroup><col class="club-col">']
    parts += ['<col>' for _ in weeks] + ['<col class="avg-col"></colgroup><thead><tr>']
    parts += [heading("CLUB", "name")] + [heading(f"GW{w}", f"gw{w}") for w in weeks]
    parts += [heading(summary, "average"), '</tr></thead><tbody>']
    teams = []
    for team in payload["teams"]:
        games = [r for r in rows if r["team_id"] == team["id"]]
        total = aggregate(games, metric, field)
        teams.append((team, games, total))
    direction = 1 if metric == "fdr" else -1
    teams.sort(key=lambda item: (item[2] is None, direction * (item[2] or 0), item[0]["name"]))
    for team, games, total in teams:
        logo = assets["badges"].get(str(team["id"]))
        img = f'<img src="{e(logo)}" alt="">' if logo else ""
        parts.append(f'<tr data-name="{e(team["name"])}"><th scope="row">{img}{e(team["name"])}</th>')
        for w in weeks:
            matches = sorted((r for r in games if r["gameweek"] == w),
                             key=lambda r: r.get("kickoff") or "")
            value = aggregate(matches, metric, field)
            parts.append(f'<td data-key="gw{w}" data-value="{sort_value(value)}">')
            if not matches:
                parts.append('<div class="empty" title="No eligible future Premier League fixture in this GW">—</div>')
            for r in matches:
                v = r.get(field)
                date = instant(r["kickoff"]).astimezone(ET).strftime("%d %b · %H:%M") if r.get("kickoff") else "DATE TBC"
                parts.append(f'<div class="game {metric_band(metric,v)}" title="{e(date)} ET">'
                             f'<b>{e(r["opponent"])} [{e(r["venue"])}]</b>'
                             f'<strong>{metric_text(metric,v)}</strong><small>{e(date)}</small></div>')
            parts.append('</td>')
        band_value = mean([r[field] for r in games if r.get(field) is not None]) if total is not None and metric == "goals" else total
        parts.append(f'<td class="summary {metric_band(metric,band_value)}" data-key="average" data-value="{sort_value(total)}">{metric_text(metric,total)}</td></tr>')
    parts.append("</tbody></table>")
    background = assets.get("background")
    if not background:
        raise ValueError("Approved FPL-FDR template is required")
    colors = "".join(f".{key}{{background:{value};color:{'#fff' if key=='red' else '#091424'}}}" for key,value in COLORS.items())
    context = ("STALE SOURCE • " if payload.get("stale") else "") + (
        "Model only • market odds unavailable" if not payload.get("odds_updated_utc") else "Model estimates • market-informed where available")
    legend = {"fdr":"1.0–2.6 green · 2.7–3.5 cyan · 3.6–4.0 grey · 4.1–5.0 red",
              "goals":">1.50 green · 1.10–1.50 cyan · 0.61–1.09 grey · ≤0.60 red",
              "cs":">40% green · 29–40% cyan · 16–28% grey · 0–15% red"}[metric]
    # Same original artwork and metric palette as the existing FDR boards.
    css = """
*{box-sizing:border-box}body{margin:0;background:#051126;color:#f3f8ff;font-family:Arial,sans-serif}
main{width:100%;min-height:100vh;padding:0 1.4% 8%;background-size:100% 100%;background-repeat:no-repeat;background-position:center;display:flex;flex-direction:column}
header{text-align:center;padding-top:1.8vw;min-height:7.5vw;color:white;text-shadow:0 2px 8px #000}
h1{font-size:clamp(20px,2.2vw,166px);line-height:1;margin:0 auto;max-width:64%;color:#59eaff}
header p{font-size:clamp(13px,.83vw,62px);line-height:1.15;margin:.35vw 0}
.context,.legend{background:#101f32;color:#e6f4ff;padding:.4vw .7vw;font-size:clamp(12px,.6vw,45px);line-height:1.2}
.scroll{overflow-x:auto;background:#101f32;border:1px solid #36546d;padding:3px;flex:1}
table{width:100%;table-layout:fixed;border-spacing:.055vw;min-width:940px}
.club-col{width:13%}.avg-col{width:9%}
thead th{background:#203c58;color:#f5fbff;font-size:clamp(12px,.85vw,65px);padding:.38vw .15vw;cursor:pointer}
tbody th{background:#152d44;color:#f3f8ff;text-align:left;padding:0 .3vw;font-size:clamp(12px,.72vw,55px);line-height:1.1}
tbody tr:nth-child(even) th{background:#1d3852}
tbody th img{width:.9vw;min-width:18px;vertical-align:middle;margin-right:.3vw}
td{padding:0;text-align:center;vertical-align:middle;background:#1d344a}
.game{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:.12vw .5vw;padding:.15vw .2vw;line-height:1.04;min-height:2vw}
.game b{font-size:clamp(12px,.69vw,53px);white-space:nowrap}
.game strong,.summary{font-size:clamp(14px,.91vw,70px);font-weight:900;white-space:nowrap}
.game small{width:100%;font-size:clamp(10px,.46vw,35px);font-weight:700;white-space:nowrap}
.game+.game{border-top:2px solid #152d44}
.empty{color:#91a9c0;font-size:clamp(14px,.7vw,54px)}
.summary{vertical-align:middle}
th[aria-sort=ascending]::after{content:' ▲'}th[aria-sort=descending]::after{content:' ▼'}
th[data-sort]:focus-visible{outline:3px solid #59eaff;outline-offset:-3px}
.capture main{height:100vh;min-height:0;overflow:hidden;padding-bottom:6.8%;gap:4px}
.capture header{flex:none;min-height:0;height:10.8vh;padding-top:1.1vw}
.capture .scroll{min-height:0;overflow:hidden}
.capture table{height:100%;min-width:0}
.capture .game{min-height:0;padding:.05vw .15vw;gap:.08vw .35vw}
.capture .game strong,.capture .summary{font-size:clamp(14px,.82vw,63px)}
.capture .game b{font-size:clamp(12px,.63vw,48px)}
.capture .game small{font-size:clamp(10px,.42vw,32px)}
.capture td:has(.game:nth-child(2)) .game{min-height:0;gap:0 .35vw;padding:0 .15vw}
.capture td:has(.game:nth-child(2)) .game b,.capture td:has(.game:nth-child(2)) .game strong{font-size:clamp(10px,.57vw,44px)}
.capture td:has(.game:nth-child(2)) .game small{width:auto;font-size:clamp(9px,.40vw,30px)}
.capture td:has(.game:nth-child(3)) .game b,.capture td:has(.game:nth-child(3)) .game strong{font-size:clamp(9px,.47vw,36px)}
"""
    script = """
const table=document.querySelector('table');
const headers=[...table.querySelectorAll('thead th[data-sort]')];
const lowerIsBetter=document.body.dataset.metric==='fdr';
headers.forEach(h=>{
  h.tabIndex=0;
  const sort=()=>{
    const key=h.dataset.sort, prior=h.getAttribute('aria-sort');
    const asc=prior==='ascending'?false:prior==='descending'?true:key==='name'||lowerIsBetter;
    headers.forEach(other=>other.setAttribute('aria-sort',other===h?(asc?'ascending':'descending'):'none'));
    const body=table.tBodies[0], rows=[...body.rows];
    const val=r=>key==='name'?r.dataset.name:r.querySelector('[data-key="'+key+'"]')?.dataset.value;
    rows.sort((a,b)=>{
      const x=val(a),y=val(b);
      if(x===''||x==null)return y===''||y==null?a.dataset.name.localeCompare(b.dataset.name):1;
      if(y===''||y==null)return -1;
      return (asc?1:-1)*(key==='name'?x.localeCompare(y):Number(x)-Number(y))||a.dataset.name.localeCompare(b.dataset.name);
    });
    rows.forEach(r=>body.append(r));
  };
  h.addEventListener('click',sort);
  h.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();sort()}});
});
"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} · {period}</title><style>{css}{colors}</style></head>
<body class="{'capture' if capture else ''}" data-metric="{metric}"><main style="background-image:url('{e(background)}')">
<header><h1>{e(title)}</h1><p>{e(payload['season'])} · {period} · Premier League only</p>
<p>From {cutoff:%d %b %Y} ET · Data updated {stamp:%d %b %Y %H:%M} ET</p></header>
<div class="context">{e(context)} · Times ET · {'Click column headings to sort · ' if not capture else ''}H/A = home/away · — = no eligible fixture</div>
<div class="scroll">{''.join(parts)}</div><div class="legend">{e(legend)} · {'Goal total colour uses per-fixture average · ' if metric=='goals' else ''}Projections are estimates.</div>
</main><script>{script}</script></body></html>"""


def export(payload, assets, output, config):
    """Three readable 8K boards and equivalent standalone interactive HTML."""
    from playwright.sync_api import sync_playwright
    output.mkdir(parents=True, exist_ok=True)
    cutoff, weeks, rows = tomorrow_window(payload, config["rolling_gameweeks"])
    manifest = []
    with sync_playwright() as play:
        options = {"headless": True, "args": ["--no-sandbox"]}
        if os.getenv("FPL_FDR_CHROMIUM"):
            options["executable_path"] = os.environ["FPL_FDR_CHROMIUM"]
        browser = play.chromium.launch(**options)
        tab = browser.new_page(viewport={"width": 7680, "height": 4320}, device_scale_factor=1)
        for slug, title, metric, field in VIEWS:
            (output / f"{slug}.html").write_text(page(payload, assets, config, title, metric, field), encoding="utf-8")
            tab.set_content(page(payload, assets, config, title, metric, field, capture=True), wait_until="load")
            tab.evaluate("document.fonts.ready")
            overflow = tab.evaluate("""() => [...document.querySelectorAll('header,.scroll,table,.game,tbody th')].filter(e=>e.scrollWidth>e.clientWidth+3||e.scrollHeight>e.clientHeight+3).map(e=>e.tagName+'.'+e.className+' '+e.scrollWidth+'x'+e.scrollHeight+' vs '+e.clientWidth+'x'+e.clientHeight).slice(0,5)""")
            if overflow or tab.locator("tbody tr").count() != len(payload["teams"]):
                raise ValueError(f"Planning layout or coverage failure: {slug}: {overflow}")
            tab.screenshot(path=str(output / f"{slug}.png"), animations="disabled")
            text = caption(payload, weeks, title, config)
            (output / f"{slug}-caption.txt").write_text(text, encoding="utf-8")
            (output / f"{slug}-hashtags.txt").write_text(config["hashtags"], encoding="utf-8")
            manifest.append({"file":f"{slug}.png", "view":metric, "width":7680, "height":4320,
                             "weeks":weeks, "from_et":cutoff.isoformat(), "team_ids":[t["id"] for t in payload["teams"]]})
        browser.close()
    (output / "image_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
