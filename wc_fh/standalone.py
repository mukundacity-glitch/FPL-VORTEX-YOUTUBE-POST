"""Isolated WC/FH workflow; retains original notebook modules as historical source."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .controls import request_controls, requested_chips, controls_for_chip, save_selection, TASKS
from .catalog import save_catalog
from .model import build_pool, make_catalog, make_plan, deadline, MODEL
from .broadcast import prepare_media, render_plan, write_json
from .publish_private import build_packages, publish
from .standalone_support import fetch_live_fpl_data

def relevant_digest(data, ids, weeks):
    players=[]
    for p in sorted(data["elements"],key=lambda p:int(p["id"])):
        if int(p["id"]) in ids:
            players.append({k:p.get(k) for k in ("id","web_name","team","element_type","now_cost","status",
                        "chance_of_playing_next_round","ep_next","form","points_per_game")})
    fixtures=[{k:f.get(k) for k in ("id","event","team_h","team_a","team_h_difficulty","team_a_difficulty","finished","kickoff_time")}
              for f in sorted(data["fixtures"],key=lambda f:int(f["id"])) if f.get("event") in weeks]
    payload=dict(gw=data["next_gameweek"],deadline=data["deadline"],players=players,fixtures=fixtures,
                 teams=[{k:t.get(k) for k in ("id","name","short_name")} for t in sorted(data["teams"],key=lambda t:int(t["id"]))])
    return hashlib.sha256(json.dumps(payload,sort_keys=True,allow_nan=False).encode()).hexdigest()

def verify_freshness(root, data=None, now=None):
    meta=json.loads((root/"source.json").read_text())
    now=now or datetime.now(timezone.utc)
    data=data or fetch_live_fpl_data()
    capture=datetime.fromisoformat(meta["captured_at"])
    if not timedelta(minutes=-5)<=now-capture<=timedelta(hours=3) or deadline(data)<=now:
        raise RuntimeError("WC/FH snapshot is stale or the deadline has passed")
    if relevant_digest(data,set(meta["ids"]),meta["weeks"])!=meta["digest"]:
        raise RuntimeError("Selected squad facts or fixtures changed; render again before uploading.")

def run(root,assets,controls=None,data=None):
    controls=controls or request_controls()
    data=data or fetch_live_fpl_data()
    now=datetime.now(timezone.utc)
    if deadline(data)<=now:
        raise RuntimeError("Official deadline already passed")
    weeks,pool=build_pool(data)
    catalog=make_catalog(data,weeks,pool)
    save_catalog(catalog,root/"picker")
    if controls["task"]==TASKS[1]:
        return
    plans=[]
    for chip in requested_chips(controls):
        control=controls_for_chip(controls,chip)
        plan=make_plan(catalog,control,weeks,pool)
        save_selection(catalog,control,root)
        plans.append(plan)
    ids=sorted({p["id"] for plan in plans for p in plan["players"]})
    selected_weeks=sorted({w for plan in plans for w in plan["weeks"]})
    write_json(root/"source.json",dict(model=MODEL,captured_at=now.isoformat(),ids=ids,weeks=selected_weeks,
                                      digest=relevant_digest(data,set(ids),selected_weeks),deadline=data["deadline"]))
    masters=prepare_media(assets)
    manifest=dict(render_plan(root,assets,masters,plan) for plan in plans)
    write_json(root/"delivery_manifest.json",manifest)
    build_packages(root)  # Render-only also produces matching metadata and thumbnails.

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--publish",action="store_true")
    args=parser.parse_args()
    root=Path(os.environ["WC_FH_OUTPUT_ROOT"]).resolve()
    if args.publish:
        verify_freshness(root)
        publish(root)
    else:
        run(root,Path(os.environ["FPL_MEDIA_ASSET_DIR"]).resolve())

if __name__=="__main__":
    main()
