"""Day 2-only FDR live calculation. No workflow, publication, or archived forecast dependency."""
from argparse import ArgumentParser
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json
import os
import math

from day2.data import require_results_included
from . import availability, odds
from .config import load
from .feeds import Client, bootstrap as validate_bootstrap, fixtures as validate_fixtures
from .forecast import forecasts, season_of
from .normalise import matches
from .source import collect, module
from .temporal import training_rows, instant


def espn_unavailable(error):
    # Phase 3A transport adds a sanitized status/attempt suffix. Match only
    # the exact approved ESPN endpoints, never an identity/schema failure.
    message = str(error).split("; ", 1)[0]
    return message in {
        "Feed unavailable: site.api.espn.com/apis/site/v2/sports/soccer/eng.1/" + endpoint
        for endpoint in ("scoreboard", "summary")
    }


def inputs_for_forecast(model, client, boot, fixture_rows, inputs, now, config, season, url):
    base, _ = collect(model, client, boot, fixture_rows, inputs, now)
    training = matches(model.PHASE1_FPL_CORE_ROOT, model, boot)
    # Exact current-season effective sample weights from the FDR producer.
    counts = {}
    strength_cfg = config["strength"]
    full_season = f"{int(season[:4])}-{int(season[:4])+1}"
    for match in training_rows(training, now):
        kickoff = instant(match["kickoff"])
        if match["season"] != full_season or kickoff + timedelta(hours=strength_cfg["completion_buffer_hours"]) >= now:
            continue
        weight = .5 ** ((now-kickoff).total_seconds()/86400/strength_cfg["half_life_days"])
        if match["red_card"]:
            weight *= strength_cfg["red_card_weight"]
        for side in ("home","away"):
            counts[match[side]] = counts.get(match[side],0.) + weight
    print("[DAY 2 FDR] 3/4 Availability and market inputs", flush=True)
    summaries = {}
    for player in boot["elements"]:
        if player.get("status") == "a" or int(player.get("minutes") or 0) < config["availability"]["minimum_minutes"]:
            continue
        try:
            def valid_summary(data):
                if not isinstance(data.get("history"), list):
                    raise ValueError("Invalid player summary")
            feed = client.feed(f"element-{player['id']}", url+f"element-summary/{player['id']}/", "history", valid_summary)
            if not feed.stale:
                summaries[player["id"]] = feed.data
        except (RuntimeError, ValueError):
            pass
    available = availability.estimate(boot, summaries, config["availability"])
    try:
        market, market_status = odds.collect(client, boot, fixture_rows, now, config["market"], model._vx_norm_team_name)
    except RuntimeError:
        market, market_status = {}, "Market unavailable; model-only forecasts"
    return base, counts, available, market, market_status


def canonical_ratings(output, cache, target_gw, validated_v3):
    """Stage the exact master team forecast in the existing FDR file contract."""
    from day2.shared import frozen
    from day2.ratings import canonical_team_projection
    if validated_v3 is None:
        raise ValueError("Canonical Day 2 team forecast requires the validated master edition")
    boot, fixtures = frozen("bootstrap"), frozen("fixtures")
    doc=validated_v3(boot,fixtures,target_gw)
    if not doc or doc.get("schema")!="day2-canonical-master-v1":
        raise ValueError("Canonical Day 2 team forecast is missing")
    source=doc["cutoff"]
    now=datetime.now(timezone.utc)
    if instant(source)>now:
        raise ValueError("Canonical team forecast is future-dated")
    require_results_included(instant(source),fixtures)
    future=[f for f in fixtures if f.get("event") is not None and f["event"]>=target_gw]
    if any(f.get("finished") for f in future):
        raise ValueError("Canonical future fixture is finished")
    by_id={r["fixture_id"]:r for r in doc["tables"]["team_fixture"]}
    if len(by_id)!=len(doc["tables"]["team_fixture"]):
        raise ValueError("Duplicate canonical team projection")
    pending={r["id"] for r in doc["tables"]["pending_fixtures"]}
    if set(by_id)|pending != {f["id"] for f in future}|{f["id"] for f in fixtures if f.get("event") is None}:
        raise ValueError("Canonical team fixture coverage mismatch")
    if pending & {f["id"] for f in future}:
        raise ValueError("Canonical FDR has incomplete assigned fixtures")
    rows=[]
    versions=set()
    for f in future:
        r=by_id[f["id"]];versions.add(r["model_version"])
        if (r["gameweek"],r["home_team_id"],r["away_team_id"],instant(r["kickoff_time"]))!=(f["event"],f["team_h"],f["team_a"],instant(f["kickoff_time"])):
            raise ValueError("Canonical team fixture identity changed")
        if instant(r["forecast_timestamp"])!=instant(source):
            raise ValueError("Canonical team forecast timestamp mismatch")
        for side,other,team,opponent,venue in (("home","away",f["team_h"],f["team_a"],"H"),("away","home",f["team_a"],f["team_h"],"A")):
            attack,defence,overall=(r[f"{k}_fdr_{side}"] for k in ("attack","defence","overall"))
            if not all(type(v) in (int,float) and math.isfinite(v) and 1<=v<=5 for v in (attack,defence,overall)) or not math.isclose(overall,(attack+defence)/2,abs_tol=1e-10,rel_tol=0):
                raise ValueError("Invalid canonical FDR")
            rows.append(dict(fixture_id=f["id"],gameweek=f["event"],team_id=team,opponent_id=opponent,
                venue=venue,kickoff=f["kickoff_time"],attack_fdr=attack,defence_fdr=defence,overall_fdr=overall,
                projected_goals=r[f"model_lambda_{side}"],projected_goals_against=r[f"model_lambda_{other}"],
                cs_probability=r[f"{side}_clean_sheet_probability"],win_probability=r[f"{side}_win_probability"],
                draw_probability=r["draw_probability"],loss_probability=r[f"{other}_win_probability"],
                model_version=r["model_version"],generated_at_utc=source,source_name="MY-FPL-DATA",
                market_weight=0,availability_applied=False))
    if versions!={doc.get("selected_team_fdr_model")} or None in versions or len(rows)!=2*len(future):
        raise ValueError("Incomplete or mixed canonical FDR edition")
    ratings={(r["fixture_id"],r["team_id"]):r for r in rows}
    for f in future:
        canonical_team_projection(dict(fixture_id=f["id"],home_team_id=f["team_h"],away_team_id=f["team_a"]),ratings)
    version=versions.pop()
    payload=dict(season=doc["season"],model_version=version,execution_mode="live",
                 as_of_utc=source,generated_at_utc=source,prediction_as_of_utc=source,
                 preview_gw=target_gw,selected_model="canonical_master",market_status="MY-FPL-DATA; no local forecast recomputation",
                 master_run_id=doc["master_run_id"],forecast_sha256=doc["forecast_sha256"],rows=rows)
    raw=json.dumps(payload,allow_nan=False,indent=2).encode()
    output,cache=Path(output),Path(cache)
    output.mkdir(parents=True,exist_ok=False);cache.mkdir(parents=True,exist_ok=True)
    (output/"forecasts.json").write_bytes(raw)
    (output/"manifest.json").write_text(json.dumps(dict(season=doc["season"],model_version=version,
         sha256={"forecasts.json":sha256(raw).hexdigest()})))
    print(f"[DAY 2 FDR] Verified MY-FPL-DATA team forecast: {len(rows)} rows, no local computation",flush=True)


def generate(output, cache, target_gw, *, validated_v3=None):
    if os.environ.get("VORTEX_DAY2_CANONICAL_REQUIRED")=="1":
        return canonical_ratings(output,cache,target_gw,validated_v3)
    config = load()
    now = datetime.now(timezone.utc)
    output, cache = Path(output), Path(cache)
    output.mkdir(parents=True, exist_ok=False)
    cache.mkdir(parents=True, exist_ok=True)
    client = Client(cache / "feeds", config["source"], now)
    url = config["source"]["fpl_base"]
    print("[DAY 2 FDR] 1/4 Fresh official observations", flush=True)
    boot_feed = client.feed("bootstrap", url+"bootstrap-static/", "bootstrap", validate_bootstrap, force_refresh=True)
    fixtures_feed = client.feed("fixtures", url+"fixtures/", "fixtures", validate_fixtures, force_refresh=True)
    try:
        news_feed = client.feed("player_news", url+"bootstrap-static/", "news", validate_bootstrap)
    except RuntimeError:
        news_feed = replace(boot_feed, stale=True)
        client.feeds["player_news"] = news_feed
    boot, fixture_rows = dict(boot_feed.data), fixtures_feed.data
    boot["elements"] = news_feed.data["elements"]
    validate_bootstrap(boot)
    validate_fixtures(fixture_rows)
    source_stamp = min(f.as_of_utc for f in (boot_feed, fixtures_feed, news_feed))
    teams = {t["id"] for t in boot["teams"]}
    events = {e["id"]: e for e in boot["events"]}
    if any(f["team_h"] not in teams or f["team_a"] not in teams or
           (f.get("event") is not None and f["event"] not in events) for f in fixture_rows):
        raise ValueError("Fixtures and bootstrap disagree on club or event identities")
    upcoming = min((e["id"] for e in events.values()
                    if instant(e["deadline_time"]) > now), default=None)
    if upcoming != target_gw:
        raise ValueError("Day 2 FDR preview gameweek changed")
    season = season_of(boot)
    inputs = cache / season
    inputs.mkdir(exist_ok=True)
    print("[DAY 2 FDR] 2/4 Verified historical inputs and incumbent team model", flush=True)
    model = module(client, inputs, config["source"])
    try:
        base, counts, available, market, market_status = inputs_for_forecast(
            model, client, boot, fixture_rows, inputs, now, config, season, url)
        fallback = False
    except RuntimeError as exc:
        if not espn_unavailable(exc) or validated_v3 is None:
            raise
        # Never guess when a red card occurred. Use the checked player edition's
        # team rates, which already include team context, with the same FDR bands.
        doc = validated_v3(boot, fixture_rows, target_gw)
        if not doc:
            raise ValueError("Missing validated V3 rates for FDR recovery") from exc
        base = doc["tables"]["team_fixture"]
        source_stamp = min(source_stamp, doc["cutoff"], key=instant)
        counts, market = {}, {}
        available = {tid: dict(attack_multiplier=1., defence_multiplier=1.) for tid in teams}
        market_status = "ESPN unavailable. Verified master V3 team rates, no market blend."
        print("::warning::" + market_status, flush=True)
        fallback = True
    # Incumbent selection is fixed in FPL-FDR. Historical replay only supplies
    # completed-fixture rows and challenger calibration, neither used by Day 2.
    # Do not drop any scheduled preview fixture or alter future equations.
    future = [f for f in fixture_rows if f.get("event") is not None and f["event"] >= target_gw]
    if not future or any(f.get("finished") for f in future):
        raise ValueError("Unexpected completed or missing preview fixtures")
    print("[DAY 2 FDR] 4/4 Calculate and verify upcoming fixture forecasts", flush=True)
    rows, _ = forecasts(boot, future, base, SimpleNamespace(counts=counts), None,
                        {"selected":"baseline"}, [], market, available, config, now, source_stamp)
    if fallback:
        for row in rows:
            row.update(source="Verified master V3 team projection", availability_applied=False,
                       status="ESPN unavailable, model-only FDR")
    recorded = datetime.now(timezone.utc)
    for stamp in (instant(source_stamp), now):
        if not timedelta(0) <= recorded-stamp <= timedelta(hours=12):
            raise ValueError("Local FDR observations are not current")
    if recorded >= instant(events[target_gw]["deadline_time"]):
        raise ValueError("Day 2 FDR deadline crossed")
    expected = {(f["id"], t) for f in future for t in (f["team_h"], f["team_a"])}
    if len(rows) != len(expected) or {(r["fixture_id"],r["team_id"]) for r in rows} != expected:
        raise ValueError("Incomplete local FDR coverage")
    from day2.ratings import canonical_team_projection
    ratings = {(r["fixture_id"],r["team_id"]):r for r in rows}
    for fixture in future:
        canonical_team_projection(dict(fixture_id=fixture["id"],home_team_id=fixture["team_h"],
                                       away_team_id=fixture["team_a"]), ratings)
    payload = dict(season=season, model_version=config["model_version"], execution_mode="live",
                   as_of_utc=source_stamp, generated_at_utc=now.isoformat(),
                   prediction_as_of_utc=recorded.isoformat(), preview_gw=target_gw,
                   selected_model="v3_team_rates" if fallback else "baseline", market_status=market_status, rows=rows)
    raw = json.dumps(payload, allow_nan=False, indent=2).encode()
    (output/"forecasts.json").write_bytes(raw)
    (output/"manifest.json").write_text(json.dumps(dict(season=season,model_version=config["model_version"],
        sha256={"forecasts.json":sha256(raw).hexdigest()})))
    print(f"[DAY 2 FDR] Complete: {len(rows)} team-fixture rows; {len(market)} market fixtures; {market_status}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--target-gw", type=int, required=True)
    args = parser.parse_args()
    from ...master import load_edition
    generate(args.output, args.cache, args.target_gw, validated_v3=load_edition)
