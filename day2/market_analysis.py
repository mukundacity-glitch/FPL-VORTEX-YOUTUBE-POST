"""Day 2 evidence-led player analysis. No external forecast or inferred statistics."""
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from html import escape


def number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if isfinite(value) else None


def history(events, target, fetch):
    weeks = sorted(e["id"] for e in events if type(e.get("id")) is int
                   and 0 < e["id"] < target and e.get("finished") is True
                   and e.get("data_checked") is True)[-5:]
    if not weeks or weeks != list(range(weeks[0], target)):
        return {}
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            docs = list(pool.map(fetch, weeks))
        out = {}
        for gw, doc in zip(weeks, docs):
            for e in doc["elements"]:
                if type(e["id"]) is not int:
                    continue
                stats = e["stats"]
                out.setdefault(e["id"], []).append(dict(gw=gw, **{
                    k: number(stats.get(k)) for k in
                    ("total_points", "minutes", "goals_scored", "assists", "expected_goals")}))
        return {pid: rows for pid, rows in out.items() if [r["gw"] for r in rows] == weeks}
    except (OSError, KeyError, TypeError, ValueError):
        return {}


def enrich(directory, players, fixtures, projections, target, ratings, recent):
    horizon = min(5, 39 - target)
    future = sorted((f for f in fixtures if type(f.get("event")) is int
                     and target <= f["event"] < target + horizon),
                    key=lambda f: (f["event"], f.get("kickoff_time") or "", f.get("id", 0)))
    for pid, row in directory.items():
        p, forecast = players[pid], projections.get(pid)
        for k in ("total_points", "form", "goals_scored", "assists", "expected_goals",
                  "expected_assists", "minutes", "starts", "selected_by_percent",
                  "transfers_in_event", "transfers_out_event"):
            row[k] = number(p.get(k))
        row["availability"] = p.get("status") if p.get("status") in ("a", "d", "i", "s", "u", "n") else None
        valid = row["xpts"] is not None
        row["xmins"] = number(getattr(forecast, "next_minutes", None)) if valid else None
        probability = number(getattr(forecast, "start_probability", None)) if valid else None
        row["start_pct"] = probability*100 if probability is not None and 0 <= probability <= 1 else None
        points = getattr(forecast, "points", ())
        row["horizon"] = horizon
        row["long_xpts"] = (number(forecast.total(horizon)) if valid and len(points) >= horizon
                            and all(number(v) is not None and number(v) >= 0 for v in points[:horizon]) else None)
        row["recent"] = recent.get(pid, [])
        row["run"] = []
        for f in future:
            club = row["club_id"]
            if f.get("team_h") != club and f.get("team_a") != club:
                continue
            rating = number(ratings.get((f.get("id"), club), {}).get("overall_fdr"))
            row["run"].append(dict(gw=f["event"], fdr=rating if rating is not None and 1 <= rating <= 5 else None,
                                   venue="H" if f.get("team_h") == club else "A"))
        row["fdr"] = next((f["fdr"] for f in row["run"] if f["gw"] == target), None)
        vals = [f["fdr"] for f in row["run"]]
        row["avg_fdr"] = sum(vals)/len(vals) if vals and all(v is not None for v in vals) else None
    for row in directory.values():
        peers = [p for p in directory.values() if p["pos"] == row["pos"]]
        for metric, key in (("total_points", "points_rank"), ("long_xpts", "forecast_rank")):
            vals = [p[metric] for p in peers if p[metric] is not None]
            row[key] = (1+sum(v > row[metric] for v in vals), len(vals)) if vals and row[metric] is not None else None
        alternatives = [p for p in peers if p["id"] != row["id"] and p["availability"] == "a"
                        and p["price"] is not None and row["price"] is not None
                        and p["price"] <= row["price"] and p["long_xpts"] is not None
                        and row["long_xpts"] is not None and p["long_xpts"] > row["long_xpts"]]
        best = max(alternatives, key=lambda p: (p["long_xpts"], -p["price"], -p["id"]), default=None)
        row["alternative"] = {k: best[k] for k in ("name","price","long_xpts")} if best else None


def analysis(p, fixture_text):
    """Compact, bounded narration using the same metrics as the player card."""
    group = p["feature_group"]
    n = lambda key: number(p.get(key))
    parts = []
    if group in ("BUY", "SELL"):
        count = n("transfers_in_event" if group == "BUY" else "transfers_out_event")
        if count is not None:
            parts.append(f"{int(count):,} transfers {'in' if group == 'BUY' else 'out'}.")
    else:
        parts.append("Positive price-rise signal, not a guarantee.")
    output = []
    for key, fmt, label in (("price",".1f","million pounds"),("total_points",".0f","season points"),("form",".1f","FPL form")):
        if n(key) is not None:
            output.append(f"{format(n(key),fmt)} {label}")
    if output:
        parts.append(", ".join(output)+".")
    if p.get("points_rank"):
        rank, size = p["points_rank"]
        parts.append(f"Points rank {rank} of {size} in his position.")
    if n("goals_scored") is not None and n("assists") is not None:
        parts.append(f"{p['goals_scored']:.0f} goals, {p['assists']:.0f} assists.")
    if n("expected_goals") is not None and n("expected_assists") is not None:
        parts.append(f"{p['expected_goals']:.2f} season expected goals and {p['expected_assists']:.2f} expected assists.")
    recent = p.get("recent", [])
    if recent and all(r.get("total_points") is not None for r in recent):
        parts.append(f"Last gameweek brought {recent[-1]['total_points']:.0f} points versus {sum(r['total_points'] for r in recent[:-1]):.0f} in the preceding {len(recent)-1}." if len(recent)>1 else f"Last gameweek: {recent[-1]['total_points']:.0f} points.")
    parts.append("Next: "+fixture_text+ (f", difficulty {p['fdr']:g}." if n("fdr") is not None else "."))
    if n("xpts") is not None:
        parts.append(f"Vortex projects {p['xpts']:.2f} points next gameweek.")
    if n("long_xpts") is not None:
        parts.append(f"{p['long_xpts']:.2f} over {p['horizon']} gameweeks"+(f", average difficulty {p['avg_fdr']:.1f}." if n("avg_fdr") is not None else "."))
    if n("xmins") is not None:
        parts.append(f"{p['xmins']:.0f} expected minutes"+(f", {p['start_pct']:.0f} percent start chance." if n("start_pct") is not None else "."))
    if n("selected_by_percent") is not None:
        parts.append(f"Overall ownership {p['selected_by_percent']:.1f} percent.")
    alternative = p.get("alternative")
    risk = p.get("availability") not in (None,"a") or (n("xmins") is not None and n("xmins") < 60)
    if alternative:
        parts.append(f"At {alternative['price']:.1f} million, {alternative['name']} projects {alternative['long_xpts']-p['long_xpts']:.2f} more points over the same run.")
    if n("long_xpts") is None or n("xmins") is None or p.get("availability") is None:
        verdict = "Verdict: insufficient verified evidence for a firm call."
    elif group == "SELL":
        verdict = "Verdict: consider selling if the gain covers transfer cost." if alternative else "Verdict: selling pressure alone is not a reason to sell."
    elif group == "BUY":
        verdict = "Verdict: monitor minutes or availability before buying." if risk else "Verdict: compare the stronger affordable alternative." if alternative else "Verdict: buy candidate, subject to squad fit."
    else:
        verdict = "Verdict: price rises alone do not justify holding a minutes risk." if risk else "Verdict: conditional hold; compare the replacement gain against transfer cost."
    # Preserve the verdict, trim lower-priority facts if speech becomes lengthy.
    while len((" ".join(parts+[verdict])).split()) > 115 and len(parts)>1:
        parts.pop(2 if len(parts)>3 else 0)
    return " ".join(parts+[verdict])


def card_stats(p):
    if p.get("feature_group") not in ("BUY","SELL","HOLD"):
        return ""
    tiles = []
    for label, key, fmt in (("POINTS","total_points",".0f"),("FORM","form",".1f"),
                            ("GOALS","goals_scored",".0f"),("ASSISTS","assists",".0f"),
                            ("SEASON xG","expected_goals",".2f"),("SEASON xA","expected_assists",".2f"),
                            ("NEXT xMIN","xmins",".0f"),("START %","start_pct",".0f"),
                            ("OWN %","selected_by_percent",".1f"),("RUN xPTS","long_xpts",".2f"),
                            ("NEXT FDR","fdr",".1f"),("AVG FDR","avg_fdr",".1f")):
        v = number(p.get(key))
        if v is not None:
            tiles.append(f'<div><small>{label}</small><b>{format(v,fmt)}</b></div>')
    return '<div class="market-stats">'+"".join(tiles)+'</div>' if tiles else ""
