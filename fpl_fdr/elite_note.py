"""Compact factual two-line footer; never label missing quotes as live odds."""
from .schedule import instant


def note_lines(payload, kind):
    rows = payload.get("rows", [])
    future = {r["fixture_id"] for r in rows if "fixture_id" in r and not r.get("finished") and not r.get("started")}
    applied = [r for r in rows if r.get("market_weight", 0) > 0 and r.get("market_as_of_utc") and not r.get("finished") and not r.get("started")]
    covered = {r["fixture_id"] for r in applied if "fixture_id" in r}
    if covered:
        stamp = min(instant(r["market_as_of_utc"]) for r in applied)
        market = f"Odds API {stamp:%d %b %H:%M} UTC · {len(covered)}/{len(future)} FX"
    else:
        market = "Odds API: no usable live quotes · model-only"
    stamp = instant(payload.get("generated_at_utc") or payload["as_of_utc"])
    report = payload.get("backtest", {})
    metrics = report.get("metrics", {}).get("baseline") or {}
    n = report.get("fixtures", 0)
    first = "FDR = (ATT + DEF) ÷ 2 · Goals / CS: Poisson + fresh market blend"
    if kind in ("rotation","calendar"):
        first += " · <72h listed rest = rotation risk; * coverage incomplete"
    else:
        first += " · AVG ranks remaining fixtures"
    if n and metrics.get("wdl_accuracy") is not None:
        gw = max(report.get("gameweeks") or [0])
        result = f"Replay GW1–{gw} · {n} FX · W/D/L {metrics['wdl_accuracy']:.0%} ({metrics['wdl_hits']}/{n}) · RMSE {metrics['goals_rmse']:.2f} · CS Brier {metrics['cs_brier']:.3f}"
    else:
        result = "Replay: no completed comparable fixtures"
    return first, f"{result} | Updated {stamp:%d %b} UTC | {market}"
