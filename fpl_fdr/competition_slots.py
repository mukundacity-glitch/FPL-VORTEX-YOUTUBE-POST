"""Six chronological club matches in a Rotation-style grid; no invented cup odds."""
import html
from statistics import mean
from zoneinfo import ZoneInfo
from .schedule import instant
from .render import CUP_ICON, rating, metric_band, metric_text, competition_label, empty_fixture_cell

def competition_slots(payload, assets, config, mode):
    count = int(payload["display_next_matches"])
    et = ZoneInfo("America/New_York")
    header = '<thead><tr><th rowspan="2" class="team">RANK / CLUB</th>'
    header += ''.join(f'<th colspan="2" class="gw-head">MATCH {i}</th>' for i in range(1,count+1))
    header += '<th rowspan="2" class="avg summary-start">AVG<br>FDR</th></tr><tr>'
    header += '<th>FIXTURE / FDR</th><th>GOALS | CS%</th>' * count + '</tr></thead><tbody>'
    body = []
    def pl_rows(team):
        return [r for r in payload["rows"] if r["team_id"] == team["id"]]
    def values(team):
        return [rating(r,mode) for r in pl_rows(team) if r.get("kickoff") and rating(r,mode) is not None]
    def rank(team):
        vals = values(team)
        return (not vals, mean(vals) if vals else 0, team["name"])
    for team in sorted(payload["teams"],key=rank):
        rows = pl_rows(team)
        games = [(instant(r["kickoff"]), "PL", r) for r in rows if r.get("kickoff")]
        games += [(instant(e["start_utc"]), e["type"], e)
                  for e in payload.get("supplemental_schedule",{}).get("events",[])
                  if team["short_name"] in e.get("team_codes",[]) and e["type"] not in ("BREAK","INTERNATIONAL")]
        games.sort(key=lambda x:(x[0],x[1],str(x[2].get("fixture_id",x[2].get("id","")))))
        pending = sorted((r for r in rows if not r.get("kickoff")),key=lambda r:r["gameweek"])
        vals = values(team)
        avg = mean(vals) if vals else None
        badge = assets["badges"].get(str(team["id"]))
        logo = f'<img src="{badge}" alt="">' if badge else ''
        name = html.escape(team["name"],quote=True)
        line = f'<tr data-team="{team["id"]}" data-name="{name}" data-fdr="{avg if avg is not None else 99}" data-goals="0" data-cs="0"><th class="team" scope="row"><div class="comp-club"><span class="rank"></span><span class="comp-club-badge">{logo}</span><span class="comp-club-name">{name}</span></div></th>'
        for at,kind,row in (games+[(None,"PL",p) for p in pending])[:count]:
            date = at.astimezone(et).strftime("%d.%m · %H:%M") if at else "DATE TBD"
            if kind=="PL":
                value = rating(row,mode)
                match = html.escape(f'{row["opponent"]}[{row["venue"]}]')
                g,cs = row.get("projected_goals"),row.get("cs_probability")
                rest = row.get("rest_days")
                rest_label = "REST ?" if rest is None else (f"{rest*24:.0f}h" if rest<3 else f"{rest:.1f}d") + ("*" if row.get("rest_basis")!="all club competitions" else "")
                rest_class = "short" if row.get("short_rest") else ""
                tip = html.escape(f'GW{row["gameweek"]} · {date} ET · listed rest {rest_label} · {row.get("rest_basis","unknown coverage")}',quote=True)
                line += f'<td class="comp-fixture-track"><button class="fixture comp-fixture {metric_band("fdr",value)}" data-tip="{tip}"><small class="comp-date">GW{row["gameweek"]} · {date}</small><b>{match}</b><span class="comp-fdr-line"><span class="fdr-value">{metric_text("fdr",value)}</span><small class="comp-rest {rest_class}">{rest_label}</small></span></button></td>'
                line += f'<td class="comp-metric-track"><span class="comp-pair"><span class="{metric_band("goals",g)}">{metric_text("goals",g)}</span><span class="comp-divider">|</span><span class="{metric_band("cs",cs)}">{metric_text("cs",cs)}</span></span></td>'
            else:
                label = competition_label(kind,row)
                mark = "—" if kind == "CHAMPIONSHIP" else CUP_ICON
                opponent = str(row.get("opponent") or "").strip()
                code = str(row.get("opponent_code") or "").strip().upper()
                if len(code)!=3 or not code.isalnum():
                    code = ''.join(c for c in opponent.upper() if c.isalnum())[:3] or "TBC"
                venue = row.get("venue")
                match = html.escape(code+(f"[{venue}]" if venue in ("H","A","N") else ""))
                tip = html.escape(f'{kind} · {opponent or "TBC"} · {date} ET · {row.get("source","verified schedule")} · No validated non-PL forecasts',quote=True)
                line += f'<td class="comp-fixture-track"><button class="fixture comp-fixture comp-cup" data-tip="{tip}"><small class="comp-date">{label} · {date}</small><b>{match}</b><span class="fdr-value">{mark}</span></button></td><td class="comp-metric-track"><span class="comp-pair comp-unavailable">— | —</span></td>'
        for _ in range(count-min(count,len(games)+len(pending))):
            line += empty_fixture_cell("No further verified club match listed",span=2)
        line += f'<td class="avg summary-start {metric_band("fdr",avg)}">{metric_text("fdr",avg)}</td></tr>'
        body.append(line)
    cols = '<colgroup><col class="club-track">' + '<col class="comp-fixture-col"><col class="comp-metric-col">'*count + '<col class="summary-track"></colgroup>'
    return '<table class="rolling-grid competition-slots" style="--slot-count:'+str(count)+'">'+cols+header+''.join(body)+'</tbody></table>'
