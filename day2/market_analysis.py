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


def enrich(directory, players, fixtures, projections, target, ratings, recent, teams=None):
    teams = teams or {}
    horizon = min(5, 39 - target)
    future = sorted((f for f in fixtures if type(f.get("event")) is int
                     and target <= f["event"] < target + horizon),
                    key=lambda f: (f["event"], f.get("kickoff_time") or "", f.get("id", 0)))
    for pid, row in directory.items():
        p, forecast = players[pid], projections.get(pid)
        for k in ("total_points", "form", "goals_scored", "assists", "expected_goals",
                  "expected_assists", "minutes", "starts", "selected_by_percent",
                  "transfers_in_event", "transfers_out_event", "penalties_order", "points_per_game"):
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
        row["xg90"] = 90*row["expected_goals"]/row["minutes"] if row["expected_goals"] is not None and row["minutes"] is not None and row["minutes"] > 0 else None
        row["xa90"] = 90*row["expected_assists"]/row["minutes"] if row["expected_assists"] is not None and row["minutes"] is not None and row["minutes"] > 0 else None
        row["xg_delta"] = row["goals_scored"]-row["expected_goals"] if row["goals_scored"] is not None and row["expected_goals"] is not None else None
        row["value"] = row["total_points"]/row["price"] if row["total_points"] is not None and row["price"] is not None and row["price"] > 0 else None
        row["model_xg"] = number(getattr(forecast, "xg", None)) if valid else None
        row["model_xa"] = number(getattr(forecast, "xa", None)) if valid else None
        row["last_points"] = row["recent"][-1]["total_points"] if row["recent"] else None
        row["last_xg"] = row["recent"][-1]["expected_goals"] if row["recent"] else None
        row["run"] = []
        for f in future:
            club = row["club_id"]
            if f.get("team_h") != club and f.get("team_a") != club:
                continue
            rating = number(ratings.get((f.get("id"), club), {}).get("overall_fdr"))
            opponent = teams.get(f.get("team_a") if f.get("team_h") == club else f.get("team_h"), {})
            row["run"].append(dict(gw=f["event"], opponent=opponent.get("short_name") or opponent.get("name") or "—", fdr=rating if rating is not None and 1 <= rating <= 5 else None,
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


def analysis(p, fixture_text, budget=100):
    """Prioritize category-specific evidence within a measured narration budget."""
    group = p["feature_group"]
    n = lambda key: number(p.get(key))
    hook, evidence, optional = [], [], []
    count = n("transfers_in_event" if group == "BUY" else "transfers_out_event")
    if group in ("BUY", "SELL") and count is not None:
        hook.append(f"{int(count):,} transfers {'in' if group == 'BUY' else 'out'}.")
    elif group == "HOLD":
        hook.append("Positive price-rise signal, not a guarantee.")
    if n("price") is not None:
        hook.append(f"£{p['price']:.1f}m" + (f", {p['total_points']:.0f} season points" if n("total_points") is not None else "") +
                    (f", form {p['form']:.1f}." if n("form") is not None else "."))
    if p.get("points_rank"):
        rank, size = p["points_rank"]
        optional.append(f"Position rank {rank} of {size}.")
    if n("goals_scored") is not None and n("assists") is not None:
        optional.append(f"{p['goals_scored']:.0f} goals, {p['assists']:.0f} assists.")
    if n("expected_goals") is not None and n("expected_assists") is not None:
        threat = f"{p['expected_goals']:.2f} season expected goals and {p['expected_assists']:.2f} expected assists."
        if n("xg90") is not None:
            threat += f" Expected goals per ninety: {p['xg90']:.2f}."
        (evidence if group in ("BUY","HOLD") else optional).append(threat)
    if n("xg_delta") is not None and abs(p["xg_delta"]) >= 1:
        optional.append(f"Goals are {abs(p['xg_delta']):.1f} {'above' if p['xg_delta']>0 else 'below'} expected goals.")
    recent = p.get("recent", [])
    if recent and all(r.get("total_points") is not None for r in recent):
        last = recent[-1]
        trend = f"Last gameweek: {last['total_points']:.0f} points"
        if last.get("expected_goals") is not None:
            trend += f", {last['expected_goals']:.2f} expected goals"
        if len(recent)>1:
            avg = sum(r["total_points"] for r in recent[:-1])/(len(recent)-1)
            trend += f"; prior {len(recent)-1} averaged {avg:.1f}"
        (evidence if group == "SELL" else optional).append(trend+".")
    if n("penalties_order") == 1:
        optional.insert(0,"First in the official FPL penalty order.")
    if group == "HOLD" and n("value") is not None:
        optional.insert(0,f"{p['value']:.1f} season points per million.")
    evidence.append("Next: "+fixture_text+(f", difficulty {p['fdr']:g}." if n("fdr") is not None else "."))
    if n("xpts") is not None:
        evidence.append(f"Vortex projects {p['xpts']:.2f} points next gameweek.")
    if n("long_xpts") is not None:
        evidence.append(f"{p['long_xpts']:.2f} over {p['horizon']} gameweeks"+(f", average difficulty {p['avg_fdr']:.1f}." if n("avg_fdr") is not None else "."))
    if n("xmins") is not None:
        evidence.append(f"{p['xmins']:.0f} expected minutes"+(f", {p['start_pct']:.0f} percent start chance." if n("start_pct") is not None else "."))
    if n("selected_by_percent") is not None:
        optional.append(f"Overall ownership {p['selected_by_percent']:.1f} percent.")
    alternative = p.get("alternative")
    risk = p.get("availability") not in (None,"a") or (n("xmins") is not None and n("xmins") < 60)
    if alternative:
        comparison = f"{alternative['name']} at £{alternative['price']:.1f}m projects {alternative['long_xpts']-p['long_xpts']:.2f} more points over the same run."
        (evidence if group in ("SELL","HOLD") else optional).append(comparison)
    if n("long_xpts") is None or n("xmins") is None or p.get("availability") is None:
        verdict = "Verdict: insufficient verified evidence for a firm call."
    elif group == "SELL":
        verdict = "Verdict: consider selling if the gain covers transfer cost." if alternative else "Verdict: selling pressure alone is not a sell case."
    elif group == "BUY":
        verdict = "Verdict: monitor minutes or availability before buying." if risk else "Verdict: compare the stronger affordable alternative." if alternative else "Verdict: buy candidate, subject to squad fit."
    else:
        verdict = "Verdict: do not hold solely for a price rise when minutes are at risk." if risk else "Verdict: conditional hold; weigh the replacement gain against transfer cost."
    # Preserve complete sentences, the market hook and the verdict. Shorter
    # retries keep the same data and remove only lower-priority detail.
    parts = hook+evidence
    while len(" ".join(parts+[verdict]).split()) > budget and len(parts)>1:
        parts.pop(-1)
    for sentence in optional:
        if len(" ".join(parts+[sentence,verdict]).split()) <= budget:
            parts.append(sentence)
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
                            ("NEXT FDR","fdr",".1f"),("AVG FDR","avg_fdr",".1f"),
                            ("xG / 90","xg90",".2f"),("xA / 90","xa90",".2f"),
                            ("LAST GW PTS","last_points",".0f"),("LAST GW xG","last_xg",".2f"),
                            ("PTS / £m","value",".1f"),("PEN ORDER","penalties_order",".0f")):
        v = number(p.get(key))
        if v is not None:
            tiles.append(f'<div><small>{label}</small><b>{format(v,fmt)}</b></div>')
    return '<div class="market-stats">'+"".join(tiles)+'</div>' if tiles else ""
