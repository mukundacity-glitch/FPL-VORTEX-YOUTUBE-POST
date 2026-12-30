"""Shared fixture swing analytics and visual presentation.

No model recomputation. Use the current unrounded overall FDR, and require
every fixture of a DGW to satisfy the cutoff. Blanks break runs.
"""
from collections import defaultdict
from math import isfinite
from statistics import mean
from html import escape

VIEWS=(
    ("06-fixture-swing-targets","Fixture Swing Targets",15,38,"THE SEASON-LONG TRANSFER EDGE"),
    ("07-midseason-swing","Midseason Swing",15,27,"MIDSEASON FIXTURE SWING INTELLIGENCE"),
    ("08-run-in-swing","Run-In Swing",28,38,"THE RUN-IN · CHIP & TRANSFER EDGE"),
)
GREEN=("#006400","#FFFFFF")
GREY=("#D1D5DB","#000000")
RED=("#DC2626","#FFFFFF")
UNKNOWN=("#20334D","#FFFFFF")
CUTOFF=3.5
MIN_RUN=5
FOOTER="Updated weekly and on every FPL-FDR refresh using the latest verified match results, team attacking/defensive strength, form inputs and VORTEX model-adjusted FDR. Ratings and future schedules may change."

def color(value):
    if value is None:return UNKNOWN
    return GREEN if value<=2 else GREY if value<=3 else RED

def valid(value):
    return type(value) in (int,float) and isfinite(value) and 1<=value<=5

def active_gw(payload):
    if "preview_gw" in payload:
        return payload["preview_gw"] or 39
    unfinished=[e["id"] for e in payload.get("events",[]) if not e.get("finished")]
    return min(unfinished,default=15)

def group_rows(payload):
    grouped=defaultdict(list)
    seen=set()
    ids={t["id"] for t in payload["teams"]}
    for index,row in enumerate(payload["rows"],2):
        tid,gw=row["team_id"],row["gameweek"]
        if tid not in ids or not 1<=gw<=38:continue
        key=(tid,row.get("fixture_id",index))
        if key in seen:raise ValueError("Duplicate team-fixture identity in swing input")
        seen.add(key)
        grouped[tid,gw].append((index,row))
    return grouped

def view(payload, spec, *, start=None, cutoff=CUTOFF, minimum=MIN_RUN):
    slug,name,first,last,headline=spec
    start=max(first,active_gw(payload) if start is None else start)
    grouped=group_rows(payload)
    all_runs=[];grid=[]
    for team in payload["teams"]:
        tid=team["id"];cells={};runs=[];current=[]
        def flush():
            if len(current)>=minimum:
                fixtures=[r for w in current for _,r in grouped[tid,w]]
                runs.append(dict(team_id=tid,team=team["name"],code=team["short_name"],
                    start=current[0],end=current[-1],length=len(current),fixtures=len(fixtures),
                    average=mean(r["overall_fdr"] for r in fixtures),
                    opponents=" · ".join(f"{r['opponent']}[{r.get('venue','?')}]" for r in fixtures)))
            current.clear()
        for gw in range(first,last+1):
            games=[r for _,r in grouped[tid,gw]]
            verified=bool(games) and all(valid(r.get("overall_fdr")) for r in games)
            easy=verified and gw>=start and all(r["overall_fdr"]<=cutoff for r in games)
            cells[gw]={"games":games,"average":mean(r["overall_fdr"] for r in games) if verified else None,
                       "easy":easy,"included":gw>=start}
            if easy:current.append(gw)
            else:flush()
        flush()
        all_runs.extend(runs)
        grid.append({"team":team,"cells":cells,"runs":runs})
    key=lambda r:(-r["length"],r["average"],r["start"],r["team_id"])
    all_runs.sort(key=key)
    best={}
    for run in all_runs:best.setdefault(run["team_id"],run)
    ranked=list(best.values())
    ranks={r["team_id"]:i for i,r in enumerate(ranked,1)}
    grid.sort(key=lambda r:(ranks.get(r["team"]["id"],999),r["team"]["name"]))
    return dict(slug=slug,name=name,headline=headline,first=first,last=last,start=start,
                cutoff=cutoff,minimum=minimum,all_runs=all_runs,targets=ranked[:10],
                qualifying_teams=len(ranked),grid=grid,as_of=payload.get("prediction_as_of_utc") or payload["as_of_utc"])

def caption(data,config):
    span=f"GW{data['first']}–{data['last']}"
    targets=data["targets"]
    if targets:
        t=targets[0]
        insight=f"{t['code']}: {t['length']}-GW run, {t['average']:.2f} avg FDR (GW{t['start']}–{t['end']}). {data['qualifying_teams']} clubs qualify."
    else:
        insight=f"No clubs meet {data['minimum']}+ consecutive GWs at FDR ≤{data['cutoff']:g}."
    text=f"FPL VORTEX | {span} FIXTURE EDGE. {insight} Follow for weekly data-driven transfer & chip planning. FDR ≤{data['cutoff']:g}. {config['hashtags']}"
    if len(text)>280 or text.count("#")!=3:raise ValueError("Invalid fixture swing X caption")
    return text

def page(data,assets,capture=False):
    e=lambda v:escape(str(v),quote=True)
    rows=[]
    weeks=range(data["first"] if capture else max(data["first"],data["start"]),data["last"]+1)
    for record in data["grid"]:
        t=record["team"];cells=[]
        badge=assets.get("badges",{}).get(str(t["id"]))
        club=(f'<img src="{e(badge)}" alt=""> ' if badge else "")+e(t["short_name"])
        for w in weeks:
            cell=record["cells"][w]
            cards=[]
            for r in cell["games"]:
                rating=r.get("overall_fdr");rating=rating if valid(rating) else None
                bg,fg=color(rating)
                cards.append(f'<div class="swing-tile" style="background:{bg};color:{fg}">{e(r["opponent"])} [{e(r.get("venue","?"))}]<br>{rating:.2f}</div>' if rating is not None else f'<div class="swing-tile" style="background:{bg};color:{fg}">N/A</div>')
            if not cards:cards=['<div class="swing-tile swing-blank">BGW / TBC</div>']
            in_run=any(r["start"]<=w<=r["end"] for r in record["runs"])
            cells.append(f'<td class="{"swing-run" if in_run else ""}{" swing-past" if not cell["included"] else ""}">{"".join(cards)}</td>')
        rows.append(f'<tr data-swing-club="{t["id"]}"><th>{club}</th>{"".join(cells)}</tr>')
    ranked=[]
    for i,r in enumerate(data["targets"],1):
        bg,fg=color(r["average"])
        badge=assets.get("badges",{}).get(str(r["team_id"])) if not capture else None
        mark=f'<img src="{e(badge)}" alt=""> ' if badge else ""
        ranked.append(f'<tr data-swing-target="{r["team_id"]}"><td>{i:02}</td><th>{mark}{e(r["team"])}</th><td>GW{r["start"]}–{r["end"]}</td><td><b>{r["length"]} GWs</b> / {r["fixtures"]} FX</td><td style="background:{bg};color:{fg}">{r["average"]:.2f}</td><td class="swing-opps">{e(r["opponents"])}</td></tr>')
    if not ranked:ranked=['<tr><td colspan="6">No qualifying teams in the selected window.</td></tr>']
    css=__import__("pathlib").Path(__file__).with_name("swing.css").read_text()
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body class="{"swing-capture" if capture else ""}"><main class="swing-board{" swing-print" if capture else ""}"><header><div>FPL VORTEX · GW{data["first"]}–{data["last"]}</div><h1>{e(data["headline"])}</h1><p>{data["qualifying_teams"]} qualifying clubs · {len(data["all_runs"])} runs · Active from GW{data["start"]} · {data["minimum"]}+ consecutive GWs · FDR ≤{data["cutoff"]:g}</p></header><div class="swing-scroll"><table class="swing-targets"><thead><tr><th>RANK</th><th>TEAM</th><th>WINDOW</th><th>STREAK</th><th>AVG FDR</th><th>OPPONENTS</th></tr></thead><tbody>{"".join(ranked)}</tbody></table><table class="swing-grid"><thead><tr><th>CLUB</th>{"".join(f"<th>GW{w}</th>" for w in weeks)}</tr></thead><tbody>{"".join(rows)}</tbody></table></div><footer><div><span style="background:{GREEN[0]};color:{GREEN[1]}">≤2.0</span> <span style="background:{GREY[0]};color:{GREY[1]}">2.01–3.0</span> <span style="background:{RED[0]};color:{RED[1]}">&gt;3.0</span> · Gold outline = qualifying run · ≤3.5 planning cutoff includes some red fixtures · DGW: all fixtures must qualify · BGW breaks run</div><div>{e(FOOTER)} · Forecast as of {e(data["as_of"])}</div></footer></main></body></html>'
