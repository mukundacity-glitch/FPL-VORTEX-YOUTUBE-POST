"""Day 1 production observation: verified facts, not forecast replacements.

Preserve official raw inputs and original model/visual/voice implementation.
The current notebook requires fifteen verified deadline picks and a future
planning gameweek. Never invent either at a season boundary.
"""
from __future__ import annotations

import json
from .adaptive import gameweek_context, manager_points, revision_identity
from .snapshot import create_snapshot, instant, digest, index


def review_observation(review):
    gw = review["gw"]
    meta = review["provenance"]
    paths = {"/bootstrap-static/": meta["bootstrap"]["retrievedAt"],
             "/fixtures/": meta["fixtures"]["retrievedAt"],
             f"/event/{gw}/live/": meta["live"]["retrievedAt"]}
    observed = max(instant(meta[k]["retrievedAt"]) for k in
                   ("bootstrap", "fixtures", "live", "picks", "history"))
    snap = create_snapshot(review["bootstrap"], review["fixtures"],
                           {str(gw): review["live"]}, observed_at=observed.isoformat(),
                           source_times=paths)
    ctx = gameweek_context(snap)
    if ctx["review_gw"] != gw:
        raise ValueError("Review snapshot gameweek changed before scoring")
    # Official fixture lock alone is not entry settlement. Retain the existing
    # notebook's stronger two-poll final reconciliation before publishing FINAL.
    if review.get("status") != "FINAL":
        ctx["score_locked"] = False
        ctx["bonus_may_change"] = True
        ctx["autosubs_may_change"] = True
        if ctx["mode"] == "FINAL":
            ctx["mode"] = "PROVISIONAL"
    elif not ctx["score_locked"]:
        raise ValueError("Cannot present a finalized review without official fixture and score lock")
    picks_payload = review["picks"]
    score = manager_points(snap, ctx, picks_payload)
    picks = picks_payload["picks"]
    if any(type(p.get("position")) is not int for p in picks) or {p["position"] for p in picks} != set(range(1,16)):
        raise ValueError("Official deadline picks must include fifteen distinct positions")
    # The existing five-scene squad graphics render all 15 player cards.
    # Incomplete official live data is not an observed zero, even on the bench.
    rows = index(review["live"]["elements"], "live players")
    if any(type(rows.get(p["element"], {}).get("stats", {}).get("total_points")) is not int
           for p in picks):
        raise ValueError("Live points missing for an official deadline pick")
    history = dict(picks_payload["entry_history"])
    if not ctx["score_locked"]:
        history["points"] = score["observed_net"]
        history["rank"] = None
        history["overall_rank"] = None
        if score["observed_net"] is None:
            raise ValueError("Observed provisional score lacks official transfer deduction or live points")
        # Keep the actual price/bank values; don't synthesize default finances.
        for key in ("bank", "value"):
            if type(history.get(key)) is not int or history[key] < 0:
                raise ValueError("Official deadline squad financial data unavailable")
    players = {p["id"]:p for p in review["bootstrap"]["elements"]}
    remaining = [
        {"id":p["element"], "name":players[p["element"]].get("web_name"),
         "fixture_ids":ctx["player_remaining_fixtures"][p["element"]]}
        for p in picks if p["element"] in ctx["player_remaining_fixtures"] and p["position"] <= 11
    ]
    base = revision_identity(snap, ctx, render_version="day1-observed-review-v1", picks_payload=picks_payload)
    # Include the actual relevant official history, not retrieval timestamps.
    source_history = [h for h in review["history"].get("current", []) if h.get("event") in (gw, gw-1)]
    return {"mode":ctx["mode"], "focus_gw":gw, "preview_gw":ctx["preview_gw"],
            "score_locked":ctx["score_locked"], "blank_gameweek":ctx["blank_gameweek"],
            "completed_count":ctx["completed_count"], "remaining_count":ctx["remaining_count"],
            "live_count":ctx["live_count"], "remaining_starters":remaining,
            "score":score, "history_view":history,
            "revision":digest({"facts":base,"relevant_history":source_history,
                               "review_status":review["status"]})}


def provisional_headline(observation):
    gw = observation["focus_gw"]
    done, remaining = observation["completed_count"], observation["remaining_count"]
    points = observation["score"]["observed_net"]
    if observation["blank_gameweek"]:
        lead = f"Gameweek {gw} currently has no assigned fixtures."
    else:
        lead = f"Gameweek {gw}: {done} fixtures at full time, {remaining} not yet complete."
    if points is not None:
        lead += f" Our observed net score is {points} provisional points."
    return lead + " Bonus and substitutions may still change."


def provisional_close(observation, name_for):
    names = [name_for(p["id"]) for p in observation["remaining_starters"][:2]]
    names = [name for name in names if name]
    if names:
        return "Remaining club fixtures include those of " + " and ".join(names) + ". Appearances are not guaranteed."
    return "Overall rank is not settled; the official final update may change these returns."


def adapt_provisional_pitch(html, observation):
    """Keep the approved pitch layout and replace its settled-result copy.

    This template has one self-contained render call. Fail closed if changed.
    """
    if observation["score_locked"]:
        return html
    marker = "render(PY_LIVE_DATA);"
    if html.count(marker) != 1:
        raise ValueError("Missing unique approved review pitch render anchor")
    summary = {k:observation[k] for k in ("mode","focus_gw","completed_count","remaining_count","live_count")}
    # Integers and fixed mode labels only; no user/source strings in JS.
    script = r'''
const vxObserved = __OBSERVED__;
const vxMode = vxObserved.mode.replaceAll('_',' ');
const vxText = (id, text) => { const el=document.getElementById(id); if(el)el.textContent=text; };
vxText('pitchGW', 'GW'+vxObserved.focus_gw+' · '+vxMode);
vxText('footerGW', 'GAMEWEEK '+vxObserved.focus_gw+' · PROVISIONAL');
const pointsLabel=document.querySelector('#gwPoints')?.previousElementSibling;
if(pointsLabel)pointsLabel.textContent='OBSERVED NET PTS';
vxText('vsAvg','provisional · deductions applied');
vxText('overallRank','—'); vxText('rankDelta','not settled');
vxText('gwRank','—'); vxText('gwPercentile','not settled');
vxText('captainName','current official multiplier');
const ribbon=document.getElementById('analysisRibbon');
if(ribbon) {
  const rows=[['FULL TIME',vxObserved.completed_count],['REMAINING',vxObserved.remaining_count],
    ['LIVE',vxObserved.live_count],['BONUS','NOT SETTLED'],['SUBSTITUTIONS','NOT SETTLED']];
  ribbon.replaceChildren(...rows.map(([label,value])=>{
    const cell=document.createElement('div');cell.className='insight';
    const key=document.createElement('div');key.className='insightKey';key.textContent=label;
    const val=document.createElement('div');val.className='insightVal';val.textContent=value;
    cell.append(key,val);return cell;
  }));
}
'''
    return html.replace(marker, marker + script.replace("__OBSERVED__", json.dumps(summary)))


def upload_revision(render_revision, snapshot_revision, review_status):
    """Compact hash for tags/journals; unchanged legacy identity if no snapshot."""
    if snapshot_revision is None:
        return f"{render_revision or 'default'}-provisional" if review_status == "LIVE/PARTIAL" else render_revision
    import re
    if not isinstance(snapshot_revision,str) or not re.fullmatch(r"[0-9a-f]{64}", snapshot_revision):
        raise ValueError("Invalid Day 1 observed snapshot revision")
    if not isinstance(render_revision,str) or not re.fullmatch(r"[0-9a-f]{40}",render_revision):
        raise ValueError("Observed snapshot requires a verified render revision")
    if review_status not in ("FINAL","LIVE/PARTIAL"):
        raise ValueError("Invalid observed review status")
    return digest({"render":render_revision,"snapshot":snapshot_revision,"status":review_status})[:40]
