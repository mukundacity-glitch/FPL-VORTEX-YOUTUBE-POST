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
    first = "FDR = (ATT + DEF) ÷ 2" + ("" if kind=="season" else " · Goals / CS: Poisson + fresh market blend")
    if kind in ("rotation","calendar"):
        first += " · <72h listed rest = rotation risk; * coverage incomplete"
    else:
        first += " · AVG ranks remaining fixtures"
    if n and metrics.get("wdl_accuracy") is not None:
        gws = report.get("gameweeks") or []
        scope = f"GW{min(gws)}–{max(gws)}" if gws else "completed fixtures"
        result = f"Replay {scope} · {n} FX · W/D/L {metrics['wdl_accuracy']:.0%} ({metrics['wdl_hits']}/{n}) · RMSE {metrics['goals_rmse']:.2f} · CS Brier {metrics['cs_brier']:.3f}"
    else:
        result = "Replay: no completed comparable fixtures"
    archived = report.get("archived_forecast_evaluation", {})
    actual = archived.get("metrics") or {}
    if archived.get("scored_fixtures") and actual.get("wdl_accuracy") is not None:
        result = f"Verified live W/D/L {actual['wdl_hits']}/{archived['scored_fixtures']} ({actual['wdl_accuracy']:.0%}) · " + result
    if payload.get("pl_six_view"):
        live = report.get("rolling_live_accuracy", {}).get("10", {})
        values = live.get("metrics") or {}
        n_live = live.get("scored_fixtures", 0)
        if n_live and all(k in values for k in ("goals_rmse","cs_brier","cs_log_loss")):
            result = (f"Verified live last 10 settled GWs: {n_live} FX · "
                      f"RMSE {values['goals_rmse']:.2f} · CS Brier {values['cs_brier']:.3f} · "
                      f"CS log loss {values['cs_log_loss']:.3f}")
        else:
            result = "Verified live last 10 settled GWs: no scoreable original forecasts"
    return first, f"{result} | Updated {stamp:%d %b} UTC | {market}"
