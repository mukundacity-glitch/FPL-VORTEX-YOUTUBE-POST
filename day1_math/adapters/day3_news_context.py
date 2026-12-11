"""Isolated Phase 2 fixture-context math; inactive rows cannot hide adjustments."""
from math import exp, isfinite

_FIELDS = ('attack_injury_adjustment','defence_injury_adjustment','goalkeeper_adjustment',
           'manager_change_adjustment','rest_days_adjustment','lineup_confidence_adjustment',
           'penalty_taker_adjustment')


def effect(row):
    if row is None:
        return 0.,0.,0.
    if type(row['override_active']) is not bool or not all(type(row[k]) in (int,float) and isfinite(row[k]) for k in _FIELDS):
        raise ValueError('invalid news inputs')
    if not row['override_active']:
        if sum(abs(row[k]) for k in _FIELDS)>1e-12: raise ValueError('inactive but nonneutral')
        return 0.,0.,0.
    attack, defence, keeper, manager, rest, lineup, penalty = (row[k] for k in _FIELDS)
    net = manager+rest+lineup
    return attack+net,defence+keeper-net,penalty


def project(home, away):
    ha,hd,hp=effect(home)
    aa,ad,ap=effect(away)
    result={}
    for side,act,deff,pen,op_def in (('home',ha,hd,hp,ad),('away',aa,ad,ap,hd)):
        log=act+op_def
        result.update({side+'_attack_context_delta':act,side+'_defence_context_delta':deff,
                       side+'_penalty_taker_context_delta':pen,'context_'+side+'_log_adjustment':log,
                       'context_'+side+'_multiplier':exp(log),'context_'+side+'_penalty_multiplier':exp(log+pen)})
    return result


def verify_prepared_inputs(folder, manifest, goal_rows):
    """Attest Dec 8 style Phase 2 input frames using the pinned producer manifest.

    Some original packages omit all four supporting tables; that is explicit
    evidence absence, not a promise of upstream parity.
    """
    from hashlib import sha256
    import json
    from math import isclose
    from pathlib import Path

    from ..benchmark.fdr_cycle import canonical
    from ..ingestion.point_in_time import instant

    names=("fixture_context_phase2","team_news_overrides","team_context_raw","team_strength_updated")
    root=Path(folder)
    present={name for name in names if (root/(name+".json")).exists()}
    if not present:
        return dict(status="supporting_tables_absent")
    if present!=set(names):
        raise ValueError("Incomplete Day3 Phase2 prepared input tables")
    data={}
    pins={}
    for name in names:
        path=root/(name+".json")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unsafe Day3 Phase2 input artifact")
        records=json.loads(path.read_bytes())
        descriptor=manifest["input_manifest"][name]
        digest=sha256(canonical(records)).hexdigest()
        if digest!=descriptor["sha256"] or type(records) is not list or len(records)!=descriptor["rows"]:
            raise ValueError(f"Invalid pinned Day3 Phase2 input: {name}")
        data[name]=records
        pins[name]=digest

    def keyed(table,key):
        rows=data[table]
        index={key(r):r for r in rows}
        if len(rows)!=len(index):
            raise ValueError(f"Duplicate record in {table}")
        return index

    context=keyed("fixture_context_phase2",lambda r:r["fixture_id"])
    news=keyed("team_news_overrides",lambda r:(r["fixture_id"],r["team_id"]))
    strength=keyed("team_strength_updated",lambda r:r["team_id"])
    teams=keyed("team_context_raw",lambda r:r["team_id"])
    if (set(context)!={r["fixture_id"] for r in goal_rows} or set(strength)!=set(teams)):
        raise ValueError("Different Phase2 fixture or club coverage")
    checked=0
    for g in goal_rows:
        fid=g["fixture_id"]
        c=context[fid]
        common=("home_team_id","away_team_id","gameweek","data_snapshot_timestamp")
        when=instant(c["forecast_timestamp"])
        if (c["is_pre_deadline_data"] is not True or any(c[k]!=g[k] for k in common)
                or not instant(c["data_snapshot_timestamp"])<=when<=instant(g["forecast_timestamp"])):
            raise ValueError("Day3 Phase2 inputs originate from another edition")
        home,away=c["home_team_id"],c["away_team_id"]
        staged=[]
        for side,team,opponent,venue in (("home",home,away,"H"),("away",away,home,"A")):
            row=news.get((fid,team))
            if row is None or row["gameweek"]!=c["gameweek"] or row["opponent_id"]!=opponent or row["venue"]!=venue:
                raise ValueError("Missing or mismatched fixture-side news input")
            if row["override_active"] is True and (row["is_pre_deadline_data"] is not True
                    or not isinstance(row["source_timestamp"],str) or instant(row["source_timestamp"])>when):
                raise ValueError("Active Day3 news was not known before computation")
            staged.append(row)
            for target,source in ((f"{side}_attack_strength",f"updated_attack_{side}"),
                                  (f"{side}_defensive_weakness",f"updated_defence_{side}"),
                                  (f"{side}_penalty_attack_signal","updated_penalty_attack_signal"),
                                  (f"{side}_penalty_defence_signal","updated_penalty_defence_signal")):
                if not isclose(g[target],strength[team][source],rel_tol=0,abs_tol=1e-12):
                    raise ValueError("Phase3 team strengths differ from the prepared inputs")
        for name,expected in project(*staged).items():
            if (not isclose(c[name],expected,rel_tol=0,abs_tol=1e-12)
                    or name in g and not isclose(g[name],expected,rel_tol=0,abs_tol=1e-12)):
                raise ValueError("Phase2 context math or downstream goal input differs")
            checked+=1
    return dict(status="prepared_inputs_replayed",fixtures=len(context), context_comparisons=checked,
                source_hashes=pins, active_news_rows=sum(r["override_active"] is True for r in news.values()),
                live_strength_generation_verified=False)
