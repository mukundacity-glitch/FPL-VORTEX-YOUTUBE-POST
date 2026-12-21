"""Recompute the pinned V3 shared-match-clock return kernel on a private export.

Only whitelisted numeric definitions execute from a SHA-pinned notebook. No
notebook cells, imports, Drive I/O, narration or publishing execute. Archived
outputs are used only as comparison targets, never to fit minutes support.
"""
import ast
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ..selected_math_source import source_text

NOTEBOOK_SHA = "177d14c0a7058be21955552c5c9d0fc161b7e72486b2121eecb2d39f7a9b4380"
FUNCS = {"_vx_phase10_" + name for name in
         "return_stats build_shared_match_states sample_minutes_intervals count_goals_on_pitch simulate_fixture_return apply_match_state_copula minutes_distribution weighted_mean".split()}
ASSIGNS = {"PHASE10_" + name for name in
           "FPL_RULES GOAL_POINTS ASSIST_POINTS CS_POINTS FULL_APPEARANCE_MINUTES DEFCON_POINTS YELLOW_POINTS RED_POINTS OWN_GOAL_POINTS PENALTY_MISS_POINTS PENALTY_SAVE_POINTS RETURN_SIMULATIONS RETURN_SEED RETURN_MODEL".split()}


def _kernel(path):
    if path is None:
        source = source_text("player")
    else:
        raw = Path(path).read_bytes()
        if sha256(raw).hexdigest() != NOTEBOOK_SHA:
            raise ValueError("Unrecognized math source")
        source = "".join(json.loads(raw)["cells"][18]["source"])
    allowed = []
    names = set()
    for n in ast.parse(source).body:
        if isinstance(n, ast.FunctionDef) and n.name in FUNCS:
            allowed.append(n)
            names.add(n.name)
        if (isinstance(n, ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id in ASSIGNS):
            allowed.append(n)
            names.add(n.targets[0].id)
    if names != FUNCS | ASSIGNS or len(allowed) != len(names):
        raise ValueError("Incomplete or ambiguous numeric kernel")
    ns = dict(pd=pd, np=np, math=math, PHASE10_RULES_SEASON="2026/27",
              PHASE10_RULES_VERSION="FPL-2026-27-CORE+BPS-v4", PHASE10_RULES_VERIFIED_DATE="2026-09-14",
              _PHASE10_DRAFT_FAST=False)
    exec(compile(ast.Module(allowed, type_ignores=[]), "<pinned-math-only>", "exec"), ns)
    return ns


def support_independent(app, p60, minutes):
    """Historical support cannot change the PMF when one mass vanishes or
    the requested mean forces BOTH supports to their lower or upper bounds."""
    return (p60 <= 1e-12 or app-p60 <= 1e-12 or
            minutes >= 59*(app-p60)+90*p60 or minutes <= app-p60+60*p60)



def calculate_returns(*, notebook, fixture_points, features, role_history):
    """Original fixture and gameweek distributions from newly calculated points.

    Compute one gameweek at a time to bound memory over a full-season schedule.
    The original fixture-specific seeds and shared goal clocks are preserved.
    Double-gameweek returns sum samples, not quantiles. No archived outputs are
    read. Only complete prepared scoring inputs are accepted.
    """
    f = pd.DataFrame(fixture_points).copy()
    feat = pd.DataFrame(features).copy()
    roles = pd.DataFrame(role_history).copy()
    if (f.empty or feat.empty or f.duplicated(["fixture_id", "player_id"]).any()
            or not feat.player_id.is_unique):
        raise ValueError("Empty or duplicate forecast identity")
    ids = {r.player_id: (r.player_code, r.team_id, r.position) for r in feat.itertuples()}
    if (not f.calculation_status.eq("READY").all()
            or not f.gameweek.between(1, 38).all()
            or not f.groupby("fixture_id").gameweek.nunique().eq(1).all()
            or any(ids.get(r.player_id) != (r.player_code, r.team_id, r.position)
                   for r in f.itertuples())):
        raise ValueError("Incomplete or inconsistent analytical forecast inputs")
    if (not {"player_code", "minutes_played", "recency_weight"} <= set(roles.columns)
            or not roles.minutes_played.between(0, 130).all()
            or not roles.recency_weight.between(0, 1).all()):
        raise ValueError("Invalid role history")
    known = set(roles.player_code)
    for r in f.itertuples():
        if not (0 <= r.sixty_minute_probability <= r.appearance_probability <= 1
                and 0 <= r.expected_minutes <= 90):
            raise ValueError("Invalid fixture minutes")
        if r.player_code not in known and not support_independent(
                r.appearance_probability, r.sixty_minute_probability, r.expected_minutes):
            raise ValueError(f"Missing role evidence for player {r.player_id}")
    ns = _kernel(notebook)
    ns.update(_role=roles, _phase10_feature_idx=feat.set_index("player_id"))
    fixture_rows, weekly_rows = [], []
    for gw, group in f.groupby("gameweek", sort=True):
        ns.update(phase10_player_fixture_expected_points=group,
                  _phase10_return_samples={}, _phase10_defensive_samples={})
        for fid, fixture in group.groupby("fixture_id", sort=False):
            if set(fixture.venue) != {"H", "A"}:
                raise ValueError(f"Missing fixture side: {fid}")
            for _, side in fixture.groupby("venue"):
                rates = side.team_projected_goals.to_numpy(dtype=float)
                if not np.isfinite(rates).all() or (rates < 0).any() or not np.allclose(
                        rates, rates[0], rtol=0, atol=1e-10):
                    raise ValueError(f"Inconsistent team goals: {fid}")
        states = ns["_vx_phase10_build_shared_match_states"]()
        if set(states) != set(group.fixture_id):
            raise ValueError("Incomplete shared fixture states")
        ns["_phase10_match_state_samples"] = states
        for _, row in group.iterrows():
            key = (int(row.player_id), int(row.fixture_id))
            samples, defensive = ns["_vx_phase10_simulate_fixture_return"](row, states[key[1]])
            ns["_phase10_return_samples"][key] = samples
            ns["_phase10_defensive_samples"][key] = defensive
        ns["_vx_phase10_apply_match_state_copula"]()
        for (pid, fid), samples in ns["_phase10_return_samples"].items():
            if len(samples) != ns["PHASE10_RETURN_SIMULATIONS"] or not np.isfinite(samples).all():
                raise ValueError("Invalid simulated return samples")
            fixture_rows.append(dict(player_id=pid, fixture_id=fid,
                **ns["_vx_phase10_return_stats"](samples)))
        for pid, parts in group.groupby("player_id", sort=False):
            samples = np.sum(np.vstack([
                ns["_phase10_return_samples"][int(pid), int(fid)] for fid in parts.fixture_id
            ]), axis=0)
            weekly_rows.append(dict(player_id=int(pid), gameweek=int(gw),
                fixture_count=len(parts), analytical_xpts=float(parts.fixture_expected_points.sum()),
                **ns["_vx_phase10_return_stats"](samples)))
    fixture_stats = pd.DataFrame(fixture_rows)
    weekly = pd.DataFrame(weekly_rows)
    model = ns["PHASE10_RETURN_MODEL"]
    # Replace derived columns if the caller reruns the calculation.
    keys = ["player_id", "fixture_id"]
    f = f.drop(columns=[c for c in fixture_stats.columns if c not in keys and c in f])
    f = f.merge(fixture_stats, on=keys, how="left", validate="one_to_one")
    f["return_distribution_model"] = model
    weekly["return_distribution_model"] = model
    return f, weekly


def audit(directory, *, notebook, file_hashes, role=None, observe=None):
    """All replay comparisons are retrospective, not new pre-deadline forecasts.
    A caller-supplied role dataframe is restricted to player_code, minutes_played,
    recency_weight and must correspond to the same archived pre-deadline inputs.
    Missing role rows are not interpreted as authentic zero-history observations.
    """
    def read(name):
        raw = (Path(directory)/(name+".json")).read_bytes()
        if sha256(raw).hexdigest() != file_hashes.get(name):
            raise ValueError("Input file digest mismatch: " + name)
        return json.loads(raw)
    m, features, rows = (read(n) for n in ("manifest","phase10_player_features","player_fixture_forecast"))
    from ..ingestion.point_in_time import instant
    if (m["season"]!="2026-27" or m["phase_versions"]["phase10"]!="VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
        or m["is_pre_deadline"] is not True or instant(m["forecast_timestamp"])>=instant(m["deadline_time"])):
        raise ValueError("Unexpected edition")
    hashed = sha256(json.dumps(features,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    if hashed != m["input_manifest"]["phase10_player_features"]["sha256"]:
        raise ValueError("Player features do not match producer manifest")
    f = pd.DataFrame(rows)
    feat = pd.DataFrame(features)
    if not len(f) or not len(feat) or f.duplicated(["fixture_id","player_id"]).any() or feat.player_id.duplicated().any():
        raise ValueError("Empty or duplicate player/fixture identity")
    ns = _kernel(notebook)
    ids = {r["player_id"]: (r["player_code"],r["team_id"],r["position"]) for r in features}
    if any(ids.get(r["player_id"])!=(r["player_code"],r["team_id"],r["position"]) or
           r["model_version"]!=m["phase_versions"]["phase10"] or r["return_distribution_model"]!=ns["PHASE10_RETURN_MODEL"] or
           r["is_pre_deadline_data"] is not True or r["calculation_status"]!="READY" or
           not 0<=r["sixty_minute_probability"]<=r["appearance_probability"]<=1 or
           not 0<=r["expected_minutes"]<=90 for r in rows):
        raise ValueError("Inconsistent fixture model, input or identity")
    roles=pd.DataFrame(columns=["player_code","minutes_played","recency_weight"]) if role is None else role
    if not roles.empty and (not roles["minutes_played"].between(0,130).all()
                             or not roles["recency_weight"].between(0,1).all()):
        raise ValueError("Invalid role history")
    known = set(roles.player_code)
    ns.update(_role=roles,phase10_player_fixture_expected_points=f,_phase10_feature_idx=feat.set_index("player_id"),
              _phase10_return_samples={},_phase10_defensive_samples={})
    states=ns["_vx_phase10_build_shared_match_states"]()
    if set(states)!=set(f.fixture_id):
        raise ValueError("Incomplete two-sided fixture")
    ns["_phase10_match_state_samples"]=states
    compared=[]
    for i,r in f.iterrows():
        independent=support_independent(r.appearance_probability,r.sixty_minute_probability,r.expected_minutes)
        if not independent and r.player_code not in known:
            continue
        key=(int(r.player_id),int(r.fixture_id))
        s,d=ns["_vx_phase10_simulate_fixture_return"](r,states[key[1]])
        ns["_phase10_return_samples"][key]=s
        ns["_phase10_defensive_samples"][key]=d
        compared.append((i,key,independent))
    ns["_vx_phase10_apply_match_state_copula"]()
    counts=Counter()
    mismatches=Counter()
    for i,key,independent in compared:
        r=f.iloc[i]
        result=ns["_vx_phase10_return_stats"](ns["_phase10_return_samples"][key])
        bad=[k for k,v in result.items() if not math.isclose(r[k],v,abs_tol=5e-9,rel_tol=1e-9)]
        if bad:
            mismatches.update(bad)
        if observe is not None:
            observe(key[0], key[1], {name:float(value) for name,value in result.items()})
        counts["mismatch_rows" if bad else "matched_rows"]+=1
        counts["support_independent_rows"]+=int(independent)
        counts["matched_positive_minutes"]+=int(not bad and r.expected_minutes>0)
    return {"snapshot_id":m["snapshot_id"],"fixture_rows":len(f),"compared_rows":len(compared),
            "excluded_missing_role_rows":len(f)-len(compared),"mismatch_rows":0,**counts,
            "mismatch_fields":dict(mismatches),"draws_per_player_fixture":ns["PHASE10_RETURN_SIMULATIONS"],
            "fields_per_row":9,"outcome":"MISMATCH" if mismatches else "MATCHED_COMPARED_ROWS",
            "upstream_feature_builder_replayed":False}


# Independent recovery for this original 8 Dec 2026 edition only. This commit
# predates the 08:42:33 UTC team forecast. It is NOT asserted to be a producer
# pin: the original manifest's source_file_manifest is empty. Treat matches
# as reproduced outputs and disagreements as unexplained, never calibrate to outputs.
GW15_CORE_COMMIT = "268c38a3bf71f12c6fd8bc617e6a5f32ed0f91d2"
GW15_ROLE_BLOB_MAP_SHA256 = "b11fd7fb0b5664f375463f1a7c37b7e438477676811856476a27f64ad941778c"
GW15_CUTOFF = "2026-12-08T08:42:33.050545+00:00"
GW15_HASHES = {
    "manifest": "1ac988a867baa671fdf191a4bcf0791d08bdbaa3b445dbf9e15cdda465db57a4",
    "phase10_player_features": "ecee24e7e0f94b79a3f1cbb42da7aace29070f55a99bf560404f4849991aadee",
    "player_fixture_forecast": "20f5e3226ef66007a8605b0bc137e942032dfca148f5281980211976f421c2eb",
}


def load_gw15_roles(core_root, *, expected_map_sha=GW15_ROLE_BLOB_MAP_SHA256, cutoff_utc=GW15_CUTOFF, include_previous=False):
    """Read and verify the 29 current-season public blobs used in this replay.

    Materialize data/2026-2027/{players.csv,By Gameweek/GW*/...}
    at the exact GW15_CORE_COMMIT. Current-season matches beyond GW14 are
    deliberately ignored. Unplayed forward fixtures never supply minutes.
    """
    from hashlib import sha1
    from io import BytesIO
    root=Path(core_root)
    body={}
    files={}
    seasons=(("2025-2026",38),("2026-2027",14)) if include_previous else (("2026-2027",14),)
    for season,maxgw in seasons:
        prefix="data/"+season+"/"
        paths=[prefix+"players.csv"]+[prefix+f"By Gameweek/GW{gw}/{name}.csv"
             for gw in range(1,maxgw+1) for name in ("matches","lineups","playermatchstats")]
        for path in paths:
            p=root/path
            if not p.is_file():
                continue
            b=p.read_bytes()
            files[path]=sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
            body[path]=b
    fingerprint=sha256(json.dumps(files,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if fingerprint!=expected_map_sha:
        raise ValueError("Incomplete or corrupted GW15 point-in-time role archive")
    def table(path,cols):
        if path not in body:
            return pd.DataFrame(columns=cols)
        return pd.read_csv(BytesIO(body[path]),usecols=cols)
    frames=[]
    any_lineups=any(path.endswith("/lineups.csv") for path in body)
    for season,maxgw in seasons:
        prefix="data/"+season+"/"
        ids=table(prefix+"players.csv",["player_id","player_code"]).dropna().drop_duplicates("player_id",keep="last")
        pm=[];lineups=[]
        for gw in range(1,maxgw+1):
            prefix2=prefix+f"By Gameweek/GW{gw}/"
            dt=table(prefix2+"matches.csv",["match_id","kickoff_time"]).drop_duplicates("match_id",keep="last")
            for name,cols,out in (("lineups",["match_id","player_id"],lineups),
                                   ("playermatchstats",["match_id","player_id","minutes_played"],pm)):
                q=table(prefix2+name+".csv",cols)
                if not q.empty:
                    out.append(q.merge(ids,on="player_id",how="inner").merge(dt,on="match_id",how="left"))
        key=["player_code","match_id"]
        minutes=pd.concat(pm,ignore_index=True).drop_duplicates(key,keep="last")
        if lineups:
            lineup=pd.concat(lineups,ignore_index=True).drop_duplicates(key,keep="last")
            r=lineup.merge(minutes[key+["minutes_played"]],on=key,how="left")
        elif any_lineups:
            # The original unions all lineup frames before choosing the base.
            continue
        else:
            # Original _role fallback when the materialized runtime has no lineups.
            r=minutes
        r["minutes_played"]=r.minutes_played.fillna(0)
        when=pd.to_datetime(r.kickoff_time,utc=True,format="mixed",errors="coerce")
        cutoff=pd.Timestamp(cutoff_utc)
        if (when.dropna()>=cutoff).any():
            raise ValueError("Post-cutoff role data")
        days=(cutoff-when).dt.total_seconds().clip(lower=0)/86400
        r["recency_weight"]=np.where(when.isna(),.25,.5**(days/90))
        frames.append(r[["player_code","minutes_played","recency_weight"]])
    return pd.concat(frames,ignore_index=True)


if __name__ == "__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path,help="Private directory holding original GW15 input/output JSONs")
    cli.add_argument("--notebook",type=Path,default=Path("legacy_benchmarks/v1/notebooks/DAY3_source.ipynb"))
    cli.add_argument("--core-root",type=Path,help="Private, local immutable FPL Core role source checkout")
    args=cli.parse_args()
    role=load_gw15_roles(args.core_root) if args.core_root is not None else None
    report=audit(args.archive,notebook=args.notebook,file_hashes=GW15_HASHES,role=role)
    if role is not None:
        report.update(core_commit=GW15_CORE_COMMIT,role_blob_map_sha256=GW15_ROLE_BLOB_MAP_SHA256,
                      role_observations=len(role),role_source_is_inferred_predeadline_commit=True)
    print(json.dumps(report,indent=2))
    if report["mismatch_rows"]:
        raise SystemExit(1)
