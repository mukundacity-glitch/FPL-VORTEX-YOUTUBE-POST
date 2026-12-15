"""Market-only next-deadline board: no team strength prior or fallback."""
from datetime import datetime
from math import isfinite
import html
import numpy as np
from scipy.optimize import minimize
from .probabilities import score_matrix, summary
from .schedule import instant

SLUG = "05-market-intelligence"
TITLE = "Market edge: goals & clean sheets"


def infer(quote, probability, market):
    """Fit independent Poisson rates to de-vigged 1X2 + O/U probabilities only."""
    target = np.asarray(quote["probabilities"], dtype=float)
    if (target.shape not in ((3,), (4,)) or not np.isfinite(target).all()
            or np.any(target <= 0) or np.any(target >= 1)
            or abs(target[:3].sum()-1)>1e-6):
        return None
    line = quote.get("total_line",market["total_line"])
    if len(target)==4 and (line is None or not 0.5<=line<=8.5 or line%1!=.5):
        return None
    lo, hi = np.log([market["min_rate"], market["max_rate"]])
    def objective(log_rates):
        m = score_matrix(*np.exp(log_rates), 0., probability)
        s = summary(m)
        x, y = np.indices(m.shape)
        p = [s["home_win"],s["draw"],s["away_win"]]
        if len(target)==4:
            p.append(m[x+y>line].sum())
        return float(np.sum((np.asarray(p)-target)**2))
    starts = ((1.3,1.3), (2.2,.7), (.7,2.2))
    fits = [minimize(objective,np.clip(np.log(start),lo,hi),method="L-BFGS-B",
                     bounds=[(lo,hi)]*2) for start in starts]
    valid = [f for f in fits if f.success and isfinite(f.fun)]
    if not valid:
        return None
    fit = min(valid,key=lambda f:f.fun)
    if fit.fun > market["max_fit_loss"]:
        return None
    matrix = score_matrix(*np.exp(fit.x),0.,probability)
    s = summary(matrix)
    h,a = map(int,np.unravel_index(np.argmax(matrix),matrix.shape))
    return dict(home_goals=s["home_xg"],away_goals=s["away_xg"],
                home_cs=s["home_cs"],away_cs=s["away_cs"],
                score=[h,a],score_probability=float(matrix[h,a]),fit_loss=float(fit.fun),
                method="1X2 + O/U" if len(target)==4 else "1X2 ONLY",
                total_line=line if len(target)==4 else None)


def build(teams, events, fixtures, quotes, now, config):
    """Official data supplies schedule/identities only. Missing quotes stay null."""
    pending = [e["id"] for e in events if not e.get("finished") and e.get("deadline_time")
               and instant(e["deadline_time"]) > now]
    gw = min(pending,default=None)
    clubs = {t["id"]:t for t in teams}
    games, by_team = [], {tid:[] for tid in clubs}
    for f in sorted(fixtures,key=lambda r:(r.get("kickoff_time") or "~",r["id"])):
        if gw is None or f.get("event") != gw or f.get("started") or f.get("finished"):
            continue
        h,a = f["team_h"],f["team_a"]
        if h not in clubs or a not in clubs:
            raise ValueError("Unknown market fixture team")
        q = quotes.get(f["id"])
        result = None
        if q and f.get("kickoff_time") and instant(f["kickoff_time"]) > now:
            age = (now-instant(q["as_of_utc"])).total_seconds()
            if 0 <= age <= config["market"]["max_age_seconds"]:
                result = infer(q,config["probability"],config["market"])
                if result is None and len(q["probabilities"])==4:
                    # Only market inputs, never the incumbent model. Disclose rejected totals.
                    result = infer({**q,"probabilities":q["probabilities"][:3],"total_line":None},config["probability"],config["market"])
        game = dict(fixture_id=f["id"],home=h,away=a,
                    estimate=result,quote_as_of=q["as_of_utc"] if result else None,
                    books=q.get("books") if result else None,
                    total_books=q.get("total_books") if result else None,
                    status="accepted" if result else "missing or rejected fresh quote")
        games.append(game)
        for tid,side in ((h,"home"),(a,"away")):
            by_team[tid].append((game,side))
    rows = []
    for tid,t in clubs.items():
        matches = by_team[tid]
        complete = bool(matches) and all(g["estimate"] is not None for g,_ in matches)
        rows.append(dict(team_id=tid,code=t["short_name"].upper(),
                         fixtures=len(matches),covered=sum(g["estimate"] is not None for g,_ in matches),
                         goals=sum(g["estimate"][side+"_goals"] for g,side in matches) if complete else None,
                         cs=sum(g["estimate"][side+"_cs"] for g,side in matches)/len(matches) if complete else None))
    rows.sort(key=lambda r:(r["goals"] is None,-(r["goals"] or 0),r["code"]))
    return dict(gameweek=gw,rows=rows,matches=games,covered=sum(g["estimate"] is not None for g in games),
                as_of_utc=now.isoformat(),quote_as_of=min((g["quote_as_of"] for g in games if g["quote_as_of"]),default=None),
                method="POWER DE-VIG 1X2 + AVAILABLE HALF-GOAL TOTALS; 1X2-ONLY WHERE NEEDED; MARKET-ONLY POISSON FIT; MODAL SCORE",
                one_x_two_only=sum(g["estimate"] is not None and g["estimate"]["method"]=="1X2 ONLY" for g in games))


def caption(data, config):
    gw = f"GW{data['gameweek']}" if data["gameweek"] else "Season complete"
    ranked = [r for r in data["rows"] if r["goals"] is not None and r["cs"] is not None]
    best = max(ranked,key=lambda r:r["cs"]) if ranked else None
    lead = (f"{ranked[0]['code']} leads with {ranked[0]['goals']:.2f} projected goals. "
            f"{best['code']} has the highest clean-sheet odds ({best['cs']:.0%}). "
            if ranked else "No valid fresh quotes. ")
    coverage = f"{data['covered']}/{len(data['matches'])} fixtures covered"
    fallback = f", {data['one_x_two_only']} from 1X2 only" if data.get("one_x_two_only") else ""
    text = (f"{gw} market edge. "+lead+f"{coverage}{fallback}. "
            "Use market-implied probabilities to sharpen captaincy and transfers. "+config["hashtags"])
    if len(text)>config["caption_limit"]:
        text = f"{gw} market edge. "+lead+f"{coverage}{fallback}. Market-only estimates. "+config["hashtags"]
    if len(text)>config["caption_limit"]:
        raise ValueError("Market caption exceeds X limit")
    return text


def page(data, teams, assets, config, *, capture=False):
    from pathlib import Path
    from .render import metric_band, metric_text
    e=lambda x:html.escape(str(x),quote=True)
    clubs={t["id"]:t["short_name"].upper() for t in teams}
    def badge(tid):
        uri=assets["badges"].get(str(tid))
        return f'<img src="{e(uri)}" alt="">' if uri else ''
    def club(tid):
        return badge(tid)+f'<span>{e(clubs[tid])}</span>'
    opponents = {tid: [] for tid in clubs}
    for match in data["matches"]:
        opponents[match["home"]].append((match["away"], "H"))
        opponents[match["away"]].append((match["home"], "A"))
    def matchup(tid):
        entries = opponents[tid]
        if not entries:
            return '<span class="market-opponent">No fixture</span>'
        return '<span class="market-opponents">' + ''.join(
            f'<span class="market-opponent" data-opponent="{opp}" title="{"Home" if venue=="H" else "Away"} fixture">vs {club(opp)} ({venue})</span>'
            for opp,venue in entries) + '</span>'
    report = data.get("last_market")
    last = report if report and report.get("source") else None
    week_label = f'GW{last["gameweek"]}' if last and last["gameweek"] else "LAST GW"
    last_note = ""
    if last:
        last_note = (f'<br>{week_label} xG vs pre-match market · + above · − below · '
                     f'{last["covered"]}/{last["expected"]} matches · {e(last["source"])}')
    elif report and report.get("gameweek"):
        last_note = f'<br>GW{report["gameweek"]} xG comparison pending · {report["covered"]}/{report["expected"]} matches verified'

    def delta_cell(team_id):
        if not last:
            return ''
        value = last["deltas"].get(str(team_id))
        if value is None:
            return '<td class="market-delta no-compare">N/A</td>'
        value = round(value, 2)
        text = f"{value:+.2f}".replace("-", "−") if value else "0.00"
        return f'<td class="market-delta {"above" if value > 0 else "below" if value < 0 else "level"}">{text}</td>'

    def block(rows,label):
        cells=[]
        for r in rows:
            n=r["fixtures"]
            coverage=f' <small>{r["covered"]}/{n} FX</small>' if n!=1 or r["covered"]!=1 else ''
            per_game=r["goals"]/n if r["goals"] is not None and n else None
            cells.append(f'<tr data-market-team="{r["team_id"]}"><th class="market-club"><span class="market-club-main">{club(r["team_id"])}{coverage}</span>{matchup(r["team_id"])}</th>'
                         f'<td class="{metric_band("goals",per_game)}">{metric_text("goals",r["goals"])}</td>'
                         f'<td class="{metric_band("cs",r["cs"])}">{metric_text("cs",r["cs"])}</td>{delta_cell(r["team_id"])}</tr>')
        delta_col = '<col class="market-delta-col">' if last else ''
        delta_head = f'<th>{week_label} xG<br>vs market</th>' if last else ''
        return f'<section class="market-block market-team-block{" with-last" if last else ""}"><h2>{label}</h2><table><colgroup><col class="market-club-col"><col class="market-metric-col"><col class="market-metric-col">{delta_col}</colgroup><thead><tr><th>Club / opponent</th><th>Proj<br>goals</th><th>CS<br>odds</th>{delta_head}</tr></thead><tbody>'+''.join(cells)+'</tbody></table></section>'
    scores=[]
    for g in data["matches"]:
        v=g["estimate"]
        score=f'{v["score"][0]}–{v["score"][1]}' if v else "—"
        tip=f'MODAL SCORE PROBABILITY {v["score_probability"]:.1%} · {v["method"]}' if v else "NO VALID FRESH MARKET"
        scores.append(f'<tr data-market-match="{g["fixture_id"]}"><th>{club(g["home"])}</th><td title="{e(tip)}">{score}</td><th>{club(g["away"])}</th></tr>')
    mid=(len(data["rows"])+1)//2
    gw=f'GW{data["gameweek"]}' if data["gameweek"] else "SEASON COMPLETE"
    quote=data["quote_as_of"] or "UNAVAILABLE"
    bg=assets.get("background")
    style=f' style="--market-bg:url(&quot;{e(bg)}&quot;)"' if bg else ''
    css=Path(__file__).with_name("style.css").read_text()
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{TITLE}</title><style>{css}</style></head><body class="{"capture" if capture else ""}"><main class="market-board"{style}><header><h1>{TITLE}</h1><p>{gw} · {data["covered"]}/{len(data["matches"])} fixtures covered · market only</p></header><div class="market-grid">{block(data["rows"][:mid],"Attack rank · 01–10")}{block(data["rows"][mid:],"Attack rank · 11–20")}<section class="market-block"><h2>Most likely scorelines</h2><table><thead><tr><th>Home</th><th>Score</th><th>Away</th></tr></thead><tbody>{"".join(scores)}</tbody></table></section></div><div class="market-note">DE-VIGGED 1X2 + AVAILABLE TOTALS · {data.get("one_x_two_only",0)} FIXTURES 1X2 ONLY · CS % = PER-FIXTURE PROBABILITY · GOALS SUMMED IN DGW · — = NO VALID QUOTE / NO FIXTURE · MODAL SCORE NOT GUARANTEED<br>OLDEST ACCEPTED QUOTE: {e(quote)} · NO VORTEX MODEL BLEND{last_note}</div></main></body></html>'
