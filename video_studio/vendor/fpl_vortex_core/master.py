"""Single selected FPL Vortex research math path; not a production release."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from math import fsum, isclose, isfinite
from pathlib import Path

from .adapters.original_freehit_acquisition import run_freehit
from .adapters.day3_team_goal_components import project as project_goal_components
from .adapters.day3_team_odds import replay as replay_team_odds
from .adapters.day3_news_context import verify_prepared_inputs
from .benchmark.fdr_cycle import _write_once, canonical
from .contracts.fpl_scoring import SEASON, score_fixture, score_manager_picks, transfer_hit_points
from .contracts.shared_bundle import shared_manifest
from .ingestion.point_in_time import instant
from .publishing.day1_v3_archive import INTEGERS, STRINGS, normalize

PROFILE = {
    "version": "vortex-master-shadow-v1",
    "scoring": "official_2026_27_attributed_fixture_and_manager_scoring",
    "player_forecast": "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON",
    "team_goals": "VORTEX-V2-PHASE3-COMPONENT-TOTAL-GOAL-LAMBDA",
    "team_probabilities": "VORTEX-V1-PHASE4-BASELINE-POISSON",
    "team_fdr": "VORTEX-V1-PHASE4-POISSON-CS-FDR",
    "free_hit": "original_wc_fh_notebook",
}
TEAM_NAMES = ("team_fdr", "team_probabilities", "team_projected_goals")
HORIZONS = (1,3,5,6,8)
TABLES = ("player_fixture", "player_gameweek", "player_horizon", "team_fixture", "team_horizon")
__all__ = ["calculate_predictions", "build", "export", "read", "score_fixture", "score_manager_picks", "transfer_hit_points"]



def calculate_predictions(*, notebook, team_match_rows, team_context_rows,
                          player_rows, role_rows, player_match_rows, gameweek_rows,
                          defcon_rows, fixtures, team_codes, previous_season,
                          current_season, settled_gameweeks, target_gameweek,
                          as_of, injuries, suspensions, news=None, include_return_distributions=True):
    """One calculation entry point for team and player forecasts through GW38.

    All inputs are observed history, current squad/availability context, or
    future fixture identities. No archived forecasts are read. Data collection
    and presentation are outside this mathematical function.
    """
    from .adapters.day3_team_forecast import calculate_team_forecasts
    from .adapters.day3_player_forecast import forecast_from_history

    teams = calculate_team_forecasts(match_rows=team_match_rows,
        context_rows=team_context_rows, previous_season=previous_season,
        current_season=current_season, as_of=as_of, injuries=injuries,
        suspensions=suspensions, fixtures=fixtures,
        target_gameweek=target_gameweek, news=news)
    player_fixtures, player_gameweeks = forecast_from_history(
        team_forecast=teams, team_codes=team_codes, notebook=notebook,
        include_return_distributions=include_return_distributions,
        players=player_rows, role_rows=role_rows, match_rows=player_match_rows,
        gameweek_rows=gameweek_rows, defcon_rows=defcon_rows,
        previous_season=previous_season, current_season=current_season,
        settled_gameweeks=settled_gameweeks, target_gameweek=target_gameweek,
        as_of=as_of)
    return {"team_forecasts": teams, "player_fixture": player_fixtures,
            "player_gameweek": player_gameweeks, "start_gameweek": target_gameweek,
            "through_gameweek": 38}


def _decode(path, expected, *, compressed=False):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Wrong Master Engine pinned input: {Path(path).name}")
    return json.loads(gzip.decompress(raw) if compressed else raw)


def _keyed(items, key):
    result = {}
    for item in items:
        k = item[key]
        if type(k) is not int or k <= 0 or k in result:
            raise ValueError(f"Duplicate or invalid {key} in Master Engine source")
        result[k] = item
    return result


def _finite(x, lo=0, hi=None):
    if type(x) not in (int,float) or not isfinite(x) or x < lo or hi is not None and x > hi:
        raise ValueError("Out-of-range original team forecast")
    return float(x)


def _agree(a,b):
    if not isclose(a,b,rel_tol=1e-9,abs_tol=1e-9):
        raise ValueError("Selected Vortex team source values conflict")


def normalize_team_sources(sources, schedule, *, start, season, archived_at, fixture_generated_at, source_models=PROFILE):
    """Keep linked team goals, FDR and probabilities from the same original snapshot."""
    if set(sources) != set(TEAM_NAMES):
        raise ValueError("Missing original team component")
    fdr, probs, goals = (_keyed(sources[k],"fixture_id") for k in TEAM_NAMES)
    if set(fdr) != set(probs) or set(fdr) != set(goals):
        raise ValueError("Mixed or missing original team fixtures")
    fixture_index = _keyed(schedule["fixtures"],"id")
    dates = {r["id"]:instant(r["deadline_time"]) for r in schedule["bootstrap"]["events"]}
    expected_ids = {fid for fid, fx in fixture_index.items() if fx["event"] is not None
                    and start <= fx["event"] <= 38 and fx["kickoff_time"] is not None}
    if set(fdr) != expected_ids:
        raise ValueError("Original team forecast does not cover the pinned known schedule")
    fdr_rows = []
    for fid in sorted(fdr):
        f,p,g,fx = fdr[fid],probs[fid],goals[fid],fixture_index[fid]
        identity = (fx["event"], fx["team_h"], fx["team_a"])
        stamp = instant(g["forecast_timestamp"])
        observed = instant(g["data_snapshot_timestamp"])
        if stamp != fixture_generated_at:
            raise ValueError("Team and player sources have different forecast generations")
        if (fx["finished"] is not False or fx.get("started") is True
                or fx.get("finished_provisional") is True or fx["team_h_score"] is not None or fx["team_a_score"] is not None
                or not observed <= stamp <= archived_at < dates[start] <= instant(fx["kickoff_time"])):
            raise ValueError("Team forecast leaks post-deadline or finished fixture data")
        for row,version in ((f,source_models["team_fdr"]),(p,source_models["team_probabilities"]),
                            (g,source_models["team_goals"])):
            if ((row["gameweek"],row["home_team_id"],row["away_team_id"]) != identity
                    or row["model_version"] != version
                    or row["is_pre_deadline_data"] is not True
                    or instant(row["forecast_timestamp"]) != stamp
                    or instant(row["data_snapshot_timestamp"]) != observed
                    or not stamp <= instant(row["source_timestamp"]) <= archived_at):
                raise ValueError("Joined team components do not belong to the same Vortex snapshot")
        # Verify that archived goal rates still follow the selected original
        # equations. The context/strength/uncertainty inputs remain provenance
        # dependencies, not values reconstructed from a later official feed.
        _agree(_finite(g["home_lambda_uncertainty"]),_finite(g["away_lambda_uncertainty"]))
        rebuilt = project_goal_components(g,fixture_uncertainty=g["home_lambda_uncertainty"])
        for metric,value in rebuilt.items():
            _agree(value,_finite(g[metric]))
        w,d,l = (_finite(p[k],hi=1) for k in ("home_win_probability","draw_probability","away_win_probability"))
        _agree(fsum((w,d,l)),1.0)
        base = dict(season=season,gameweek=identity[0],fixture_id=fid,kickoff_utc=instant(fx["kickoff_time"]).isoformat())
        for venue,side,other,win,lose in (("H","home","away",w,l),("A","away","home",l,w)):
            lam = _finite(g[f"model_lambda_{side}"])
            against = _finite(g[f"model_lambda_{other}"])
            _agree(lam,_finite(f[f"model_lambda_{side}"]))
            _agree(lam,_finite(p[f"model_lambda_{side}"]))
            _agree(lam,fsum(_finite(g[f"model_lambda_{side}_{k}"]) for k in ("nonpenalty","penalty")))
            cs = _finite(p[f"{side}_clean_sheet_probability"],hi=1)
            _agree(cs,_finite(f[f"{side}_clean_sheet_probability"],hi=1))
            atk, df = (_finite(f[f"{k}_fdr_{side}"],lo=1,hi=5) for k in ("attack","defence"))
            fdr_rows.append(dict(**base,venue=venue,team_id=fx[f"team_{venue.lower()}"],
                 opponent_id=fx[f"team_{other[0]}"],projected_goals=lam,projected_goals_against=against,
                 clean_sheet_probability=cs,win_probability=win,draw_probability=d,loss_probability=lose,
                 expected_league_points=3*win+d,attack_fdr=atk,defence_fdr=df,overall_fdr=(atk+df)/2))
    replay_team_odds(sources["team_projected_goals"],sources["team_probabilities"],sources["team_fdr"])
    return sorted(fdr_rows,key=lambda r:(r["gameweek"],r["fixture_id"],r["team_id"]))


def _horizons(teams, rows, start):
    for team in sorted(teams):
        for length in HORIZONS:
            end = min(38,start+length-1)
            group = [r for r in rows if r["team_id"]==team and start<=r["gameweek"]<=end]
            count = len(group)
            yield dict(team_id=team,start_gameweek=start,end_gameweek=end,requested_gameweeks=length,
                       fixture_count=count,coverage="known_scheduled_fixtures_only",
                       projected_goals=fsum(r["projected_goals"] for r in group) if count else None,
                       attack_fdr=fsum(r["attack_fdr"] for r in group)/count if count else None,
                       defence_fdr=fsum(r["defence_fdr"] for r in group)/count if count else None,
                       overall_fdr=fsum(r["overall_fdr"] for r in group)/count if count else None)


def build(root, source_folder, pins, roster_schedule, *, budget_tenths=1000):
    """Build exactly one versioned pre-deadline shadow edition, never mix family fallbacks."""
    root, folder = Path(root), Path(source_folder)
    if set(pins) != {*TEAM_NAMES,"manifest","player_fixture_forecast","player_gameweek_forecast",
                     "player_horizon_forecast","official_schedule"}:
        raise ValueError("Master Engine requires the complete selected profile input roster")
    base = _decode(roster_schedule,pins["official_schedule"],compressed=True)
    players = normalize(folder,{k:v for k,v in pins.items() if k not in TEAM_NAMES},roster_schedule)
    info = players["metadata"]
    season,start = info["season"],info["gameweek"]
    cutoff,deadline = instant(info["archived_forecast_at"]),instant(info["target_deadline"])
    roster_at = instant(base["source_snapshot_at"])
    if not roster_at <= instant(base["generated_at"]) <= cutoff < deadline or season != SEASON or info["player_model"]!=PROFILE["player_forecast"]:
        raise ValueError("Roster was not available before the selected Vortex edition")
    teams = _keyed(base["bootstrap"]["teams"],"id")
    roster = _keyed(base["bootstrap"]["elements"],"id")
    components = {k:_decode(folder/(k+".json"),pins[k]) for k in TEAM_NAMES}
    prepared = verify_prepared_inputs(folder,_decode(folder/"manifest.json",pins["manifest"]),
                                      components["team_projected_goals"])
    team_rows = normalize_team_sources(components,base,start=start,season=season,archived_at=cutoff,
                                       fixture_generated_at=instant(info["fixture_generated_at"]))
    sides={(r["fixture_id"],r["team_id"]) for r in team_rows}
    for r in players["tables"]["player_fixture"]:
        if ((r["fixture_id"],r["team_id"]) not in sides or r["player_id"] not in roster
                or roster[r["player_id"]]["team"] != r["team_id"]):
            raise ValueError("Player edition has a mismatch with the selected team or roster")
    weekly = players["tables"]["player_gameweek"]
    # Join expected minutes/points from only the selected original player edition.
    # The original WC/FH solver receives no invented news or guessed projections.
    weekly_models = [
        dict(player_id=r["player_id"],gameweek=start,expected_minutes=r["expected_minutes"],
             gameweek_expected_points=r["analytical_xpts"],p_start=r["start_any_probability"])
        for r in weekly
    ]
    plan = run_freehit(root,list(roster.values()),list(teams.values()),base["fixtures"],
                       events=base["bootstrap"]["events"],gameweek=start,budget_tenths=budget_tenths,
                       weekly_models=weekly_models,news={},effective_at=roster_at.isoformat(),evaluated_at=cutoff.isoformat(),
                       completed_gameweeks=base["through_gameweek"])
    squad, xi = plan["squad"], plan["starting_xi"]
    squad_ids, xi_ids = {r["id"] for r in squad}, {r["id"] for r in xi}
    points = {p["player_id"]:p["analytical_xpts"] for p in weekly}
    if (len(squad) != 15 or len(squad_ids) != 15 or len(xi) != 11 or len(xi_ids) != 11
            or not xi_ids <= squad_ids <= points.keys()
            or plan["captain"]["id"] not in xi_ids or plan["vice_captain"]["id"] not in xi_ids
            or plan["captain"]["id"] == plan["vice_captain"]["id"]
            or Counter(p["position"] for p in squad) != dict(GK=2,DEF=5,MID=5,FWD=3)
            or max(Counter(p["team_id"] for p in squad).values()) > 3
            or sum(roster[p]["now_cost"] for p in squad_ids)>budget_tenths):
        raise ValueError("Selected math returned an illegal Free Hit research draft")
    _agree(plan["captain_adjusted_xpts"],fsum(points[p] for p in xi_ids)+points[plan["captain"]["id"]])
    shared = shared_manifest(root)
    return dict(metadata=dict(schema_version=PROFILE["version"], season=season, gameweek=start,
                 snapshot_id=info["forecast_snapshot_id"], target_deadline=deadline.isoformat(),
                 original_forecast_frozen_at=cutoff.isoformat(), fixture_generated_at=info["fixture_generated_at"],
                 roster_observed_at=roster_at.isoformat(),
                 selected_math=PROFILE, shared_contract_sha256=shared["contract_sha256"],source_sha256=dict(pins),
                 production_release_enabled=False, model_promotion_allowed=False, prepared_team_inputs=prepared,
                 limits=["pre-deadline research replay, not live output",
                         "no authenticated personal team state or chip recommendation",
                         "candidate benchmarks do not swap any selected formula"]),
                tables={**players["tables"],"team_fixture":team_rows,
                        "team_horizon":list(_horizons(teams,team_rows,start))},
                decisions={"generic_free_hit_draft":plan,
                           "wildcard_status":"blocked_missing_compatible_six_week_inputs",
                           "personal_transfers_status":"not_evaluated_no_authenticated_manager_state"})


def export(root, folder, pins, roster_schedule, destination, *, budget_tenths=1000):
    import pyarrow as pa
    import pyarrow.parquet as pq
    doc = json.loads(canonical(build(root,folder,pins,roster_schedule,budget_tenths=budget_tenths)))
    body = canonical(doc)
    uid = sha256(body).hexdigest()
    location = Path(destination)/uid
    _write_once(location/"master.json",body)
    manifests = {}
    for name,rows in doc["tables"].items():
        schema = _schema(pa,rows,uid)
        tab = pa.Table.from_pylist(rows,schema=schema)
        stream = pa.BufferOutputStream()
        pq.write_table(tab,stream,compression="zstd")
        binary = stream.getvalue().to_pybytes()
        path = location/(name+".parquet")
        _write_once(path,binary)
        reader=pq.ParquetFile(path)
        try:
            if reader.read(use_threads=False).to_pylist()!=rows:
                raise ValueError("Master Engine Parquet did not match canonical JSON")
        finally:
            reader.close()
        manifests[name]=dict(rows=len(rows),sha256=sha256(binary).hexdigest())
    if (location/"master.json").read_bytes()!=body:
        raise ValueError("Master Engine JSON did not match verified build")
    _write_once(location/"receipt.json",canonical(dict(**doc["metadata"], content_sha256=uid, tables=manifests)))
    if canonical(read(location, expected_sha256=uid)) != body:
        raise ValueError("Persisted Master Engine output did not round-trip")
    return location


def _schema(pa, rows, uid):
    strings = STRINGS | {"venue","kickoff_utc","coverage"}
    ints = INTEGERS | {"opponent_id","requested_gameweeks"}
    return pa.schema([(key,pa.string() if key in strings else pa.int64() if key in ints else pa.float64())
                      for key in sorted(rows[0])],
                     metadata={b"master_content_sha256": uid.encode(), b"scope": b"shadow_only"})


def read(folder, *, expected_sha256):
    """Single read contract for all consumers, without rebuilding or substituting models."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = Path(folder)
    if folder.is_symlink():
        raise ValueError("Unsafe Master Engine bundle")

    def member(filename):
        path=folder/filename
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsafe Master Engine bundle member: {filename}")
        return path.read_bytes()

    body=member("master.json")
    if sha256(body).hexdigest()!=expected_sha256:
        raise ValueError("Master Engine JSON does not match requested content identity")
    doc=json.loads(body)
    receipt=json.loads(member("receipt.json"))
    tables=receipt.pop("tables")
    if (receipt.pop("content_sha256")!=expected_sha256 or receipt!=doc["metadata"]
            or receipt["production_release_enabled"] is not False or receipt["schema_version"]!=PROFILE["version"]
            or doc["metadata"]["selected_math"]!=PROFILE or set(doc["tables"])!=set(tables)
            or set(tables)!=set(TABLES)):
        raise ValueError("Master Engine receipt does not match selected profile")
    for name in TABLES:
        binary=member(name+".parquet")
        rows=doc["tables"][name]
        spec=tables[name]
        if (sha256(binary).hexdigest()!=spec["sha256"] or type(spec["rows"]) is not int
                or spec["rows"]!=len(rows)):
            raise ValueError("Master Engine Parquet receipt mismatch")
        reader=pq.ParquetFile(pa.BufferReader(binary))
        try:
            decoded=reader.read(use_threads=False)
            if not decoded.schema.equals(_schema(pa,rows,expected_sha256),check_metadata=True) or decoded.to_pylist()!=rows:
                raise ValueError("Master Engine Parquet data or type mismatch")
        finally:
            reader.close()
    return doc


if __name__ == "__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--pins",type=Path,required=True)
    cli.add_argument("--roster-schedule",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    print(export(args.root,args.source,json.loads(args.pins.read_bytes()),args.roster_schedule,args.output))
