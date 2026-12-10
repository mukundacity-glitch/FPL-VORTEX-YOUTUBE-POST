"""Capture, freeze and score FDR forecasts independently of the production release."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from math import isclose, isfinite, log
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import re

from ..adapters.fdr_planner import HORIZONS, plan
from ..ingestion.official_team_feed import capture
from ..ingestion.point_in_time import instant
from .metrics import brier, log_loss, mae, rmse

HASH = re.compile(r"[0-9a-f]{64}")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def _digest(raw):
    return sha256(raw).hexdigest()


def _write_once(path, raw):
    """Publish fully written files by atomic create, never overwrite prior evidence."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".capture-") as temp:
        staged = Path(temp) / "payload"
        with staged.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(staged, path)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != raw:
                raise ValueError(f"Conflicting immutable evidence: {path.name}")
            return False
    return True


def _groups(report):
    rows = defaultdict(dict)
    start = report["start_gameweek"]
    for row in report["predictions"]:
        gw, fid, venue = row["gameweek"], row["fixture_id"], row["venue"]
        if (type(gw) is not int or not start <= gw <= min(38,start+7)
                or type(fid) is not int or fid < 1 or venue not in ("H","A")
                or venue in rows[(gw,fid)] or row["status"] != "research_only"):
            raise ValueError("Invalid or duplicate forecast fixture side")
        for key in ("team_id","opponent_id"):
            if type(row[key]) is not int or row[key] <= 0:
                raise ValueError("Invalid forecast club")
        if any(type(row[key]) not in (float,int) or not isfinite(row[key]) or row[key] < 0
               for key in ("projected_goals","projected_goals_against","cs_probability",
                           "win_probability","draw_probability","loss_probability")):
            raise ValueError("Invalid forecast metric")
        if (row["cs_probability"] > 1
                or not isclose(sum(row[x] for x in ("win_probability","draw_probability","loss_probability")),1,abs_tol=1e-8)):
            raise ValueError("Incoherent probability mass")
        rows[(gw,fid)][venue] = row
    for sides in rows.values():
        if set(sides) != {"H","A"}:
            raise ValueError("Only one side of forecast fixture")
        h,a = sides["H"],sides["A"]
        if not (h["team_id"] == a["opponent_id"] and a["team_id"] == h["opponent_id"]
                and h["team_id"] != a["team_id"] and instant(h["kickoff_utc"]) == instant(a["kickoff_utc"])
                and isclose(h["projected_goals"],a["projected_goals_against"],abs_tol=1e-8)
                and isclose(a["projected_goals"],h["projected_goals_against"],abs_tol=1e-8)
                and isclose(h["win_probability"],a["loss_probability"],abs_tol=1e-8)
                and isclose(h["draw_probability"],a["draw_probability"],abs_tol=1e-8)
                and isclose(h["loss_probability"],a["win_probability"],abs_tol=1e-8)):
            raise ValueError("Forecast orientation or probability mismatch")
    return rows


def freeze(report, ledger, *, now=None):
    ledger = Path(ledger)
    now = instant(now) if now else datetime.now(timezone.utc)
    observed = instant(report["source_observed_at"])
    generated = instant(report["generated_at"])
    deadline = instant(report["target_deadline"])
    if (report["mode"] != "fresh_shadow" or report["production_release_enabled"] is not False
            or not observed <= generated <= now < deadline
            or not HASH.fullmatch(report["archive_sha256"])
            or not HASH.fullmatch(report["shared_contract_sha256"])
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", report["season"])):
        raise ValueError("Only fresh pre-deadline shadow forecasts can be frozen")
    groups = _groups(report)
    if not any(gw == report["start_gameweek"] for gw,_ in groups):
        raise ValueError("No forecast fixtures in the upcoming gameweek")
    for sides in groups.values():
        if instant(sides["H"]["kickoff_utc"]) < deadline:
            raise ValueError("Unexpected pre-deadline fixture")
    raw = canonical(report)
    object_id = _digest(raw)
    # Keep one immutable first edition per model and forecast origin. The
    # actual input time is retained, so early vs near-deadline editions can
    # later be evaluated under a predeclared lead-time rule.
    model = report["model_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",model):
        raise ValueError("Unsafe model identity")
    path = ledger/"index"/report["season"]/f'{report["start_gameweek"]:02}-{model}.json'
    if path.exists() or path.is_symlink():
        return read_index(path, ledger), False
    _write_once(ledger/"forecasts"/f"{object_id}.json.gz",gzip.compress(raw,mtime=0))
    try:
        wrote = _write_once(path,canonical({"forecast_sha256":object_id}))
    except ValueError:
        # A concurrent writer may have recorded the first eligible edition.
        return read_index(path,ledger), False
    return object_id,wrote


def read_index(index, ledger):
    if index.is_symlink():
        raise ValueError("Unsafe forecast index")
    raw = index.read_bytes()
    pointer = json.loads(raw)
    if _digest(raw) != _digest(canonical(pointer)) or set(pointer) != {"forecast_sha256"}:
        raise ValueError("Invalid forecast index")
    digest = pointer["forecast_sha256"]
    if not isinstance(digest,str) or not HASH.fullmatch(digest):
        raise ValueError("Bad forecast identity")
    r = read_frozen(digest,ledger)
    if index.parent.name != r["season"] or index.name != f'{r["start_gameweek"]:02}-{r["model_id"]}.json':
        raise ValueError("Forecast index does not identify its payload")
    return digest


def read_frozen(digest, ledger):
    if not isinstance(digest,str) or not HASH.fullmatch(digest):
        raise ValueError("Bad forecast identity")
    path = Path(ledger)/"forecasts"/(digest+".json.gz")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Frozen forecast file missing")
    payload = gzip.decompress(path.read_bytes())
    if _digest(payload) != digest:
        raise ValueError("Frozen forecast file changed")
    return json.loads(payload)


def evaluate(report, result_archive, *, settlement_sha256, horizon):
    """Score previously frozen probabilities, with no evaluation for open rounds."""
    if horizon not in HORIZONS:
        raise ValueError("Unknown evaluation horizon")
    if report["mode"] != "fresh_shadow" or report["production_release_enabled"] is not False:
        raise ValueError("Not a prospective shadow forecast")
    start, end = report["start_gameweek"], min(38,report["start_gameweek"]+horizon-1)
    if not HASH.fullmatch(settlement_sha256):
        raise ValueError("Invalid settlement checksum")
    deadline = instant(report["target_deadline"])
    if not instant(report["source_observed_at"]) <= instant(report["generated_at"]) < deadline:
        raise ValueError("Frozen team forecast was not generated before deadline")
    settled = instant(result_archive["source_snapshot_at"])
    if (result_archive["period"]["season"].replace("–","-") != report["season"]
            or not instant(report["target_deadline"]) < settled <= instant(result_archive["generated_at"])):
        return None
    events = {e["id"]:e for e in result_archive["bootstrap"]["events"]}
    original_event=events.get(start)
    if original_event is None or instant(original_event["deadline_time"]) != deadline:
        return None
    if (len(events) != len(result_archive["bootstrap"]["events"]) or
            any(gw not in events or events[gw]["finished"] is not True or events[gw]["data_checked"] is not True
                for gw in range(start,end+1))):
        return None
    outcomes = {}
    for f in result_archive["fixtures"]:
        fid = f["id"]
        if fid in outcomes:
            raise ValueError("Duplicate official settled fixture")
        outcomes[fid] = f
        if type(f["event"]) is int and start <= f["event"] <= end and f["finished"] is not True:
            return None
    forecast = {(gw,fid):s for (gw,fid),s in _groups(report).items() if start <= gw <= end}
    actual_ids = {fid for fid,f in outcomes.items() if type(f["event"]) is int and start <= f["event"] <= end and f["finished"] is True}
    exclusions, goal, cs, wdl = [], [], [], []
    for (gw,fid), sides in sorted(forecast.items()):
        f = outcomes.get(fid)
        home, away = sides["H"], sides["A"]
        if (not f or f["event"] != gw or f["finished"] is not True or
                (home["team_id"],away["team_id"]) != (f["team_h"],f["team_a"]) or
                not f["kickoff_time"] or not instant(f["kickoff_time"]) < settled
                or instant(f["kickoff_time"]) != instant(home["kickoff_utc"])):
            exclusions.append(fid)
            continue
        x,y = f["team_h_score"], f["team_a_score"]
        if any(type(v) is not int or v < 0 for v in (x,y)):
            raise ValueError("Finished fixture lacks official goals")
        for side,scored,against in ((home,x,y),(away,y,x)):
            goal.append((side["projected_goals"],scored))
            cs.append((side["cs_probability"],int(against == 0)))
        probs = (home["win_probability"],home["draw_probability"],home["loss_probability"])
        label = 0 if x>y else 1 if x==y else 2
        wdl.append(-log(max(1e-12,probs[label])))
    missing = sorted(actual_ids - {fid for _,fid in forecast})
    return dict(season=report["season"], origin_gameweek=start, through_gameweek=end,
                horizon=horizon, model_id=report["model_id"], forecast_sha256=_digest(canonical(report)),
                settlement_sha256=settlement_sha256, scored_fixtures=len(wdl),
                unmatched_forecast_fixture_ids=exclusions, missing_forecast_fixture_ids=missing,
                coverage_complete=bool(wdl) and not missing and not exclusions,
                goal_mae=mae(goal) if goal else None, goal_rmse=rmse(goal) if goal else None,
                cs_brier=brier(cs) if cs else None, cs_log_loss=log_loss(cs) if cs else None,
                wdl_log_loss=sum(wdl)/len(wdl) if wdl else None, production_release_enabled=False)


def cycle(root, ledger, *, settle_only=False, load_capture=capture, bundles=None, benchmark_blend=False):
    ledger = Path(ledger)
    raw, captured = load_capture()
    capture_id = _digest(raw)
    if json.loads(gzip.decompress(raw)) != captured:
        raise ValueError("Official capture bytes do not match the decoded payload")
    saved = None
    bundle_name = None
    challenger = None
    if not settle_only and captured["next_gameweek"] is not None:
        with TemporaryDirectory(prefix="fdr-capture-") as temp:
            p = Path(temp)/"official.json.gz"
            p.write_bytes(raw)
            report = plan(root,p,expected_sha256=capture_id)
            second = plan(root,p,expected_sha256=capture_id,venue_blend=True) if benchmark_blend else None
        _write_once(ledger/"sources"/f"{capture_id}.json.gz",raw)
        saved,_ = freeze(report,ledger)
        if second is not None:
            challenger,_ = freeze(second,ledger)
        if bundles is not None:
            from ..publishing.fdr_horizon_bundle import export_fdr_horizons
            bundle_name = export_fdr_horizons(root,read_frozen(saved,ledger),bundles).name
    scored = []
    for index in sorted((ledger/"index"/captured["period"]["season"]).glob("*.json")):
        forecast_id = read_index(index,ledger)
        report = read_frozen(forecast_id,ledger)
        for horizon in HORIZONS:
            path = ledger/"scores"/f"{forecast_id}-{horizon}.json"
            if path.exists() or path.is_symlink():
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Invalid frozen FDR score file")
                existing = json.loads(path.read_bytes())
                digest = existing.get("settlement_sha256")
                if not isinstance(digest, str) or not HASH.fullmatch(digest):
                    raise ValueError("Invalid frozen FDR score settlement identity")
                source = ledger/"sources"/f"{digest}.json.gz"
                if source.is_symlink() or not source.is_file():
                    raise ValueError("Frozen FDR score settlement missing")
                body = source.read_bytes()
                if _digest(body) != digest:
                    raise ValueError("Frozen FDR score settlement changed")
                if canonical(evaluate(report, json.loads(gzip.decompress(body)),
                                      settlement_sha256=digest, horizon=horizon)) != canonical(existing):
                    raise ValueError("Frozen FDR score failed independent recalculation")
                continue
            receipt=evaluate(report,captured,settlement_sha256=capture_id,horizon=horizon)
            if receipt is not None:
                _write_once(ledger/"sources"/f"{capture_id}.json.gz",raw)
                if _write_once(path,canonical(receipt)):
                    scored.append(receipt)
    return dict(next_gameweek=captured["next_gameweek"], through_gameweek=captured["through_gameweek"],
                frozen_forecast_sha256=saved, frozen_challenger_sha256=challenger,
                verified_bundle_sha256=bundle_name, scored=scored, production_release_enabled=False)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--ledger", type=Path, required=True)
    cli.add_argument("--settle-only", action="store_true")
    cli.add_argument("--benchmark-blend", action="store_true", help="also freeze the unpromoted FDR challenger")
    cli.add_argument("--bundles", type=Path, help="optional local canonical JSON and Parquet export root")
    options = cli.parse_args()
    print(json.dumps(cycle(options.root,options.ledger,settle_only=options.settle_only,bundles=options.bundles,benchmark_blend=options.benchmark_blend),indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
