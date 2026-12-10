"""Run master-owned math locally; never dispatch or write to MY-FPL-DATA.

The currently pinned helper supplies observed data and full-season research,
not selected V3. Do not pass these forecasts to the existing video renderer.
All private outputs remain in this run's temporary directory.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .day1_shared_inputs import materialize_source, project, verified_source
from .day1_design import load_profile, render_theme
from .day1_voice import read_profile, settings
from .day1_master_presentation import font_css

MASTER_SHA = "53b8bd0635dea493dcb9217da22528b2d910f762"


def validate_metadata(meta, *, target, deadline, now):
    if (type(target) is not int or not 1 <= target <= 38
            or meta["start_gameweek"] != target
            or meta["last_gameweek"] != 38):
        raise ValueError("Master helper did not cover the requested remaining season")
    stamp = lambda key: datetime.fromisoformat(meta[key].replace("Z", "+00:00"))
    if not stamp("source_effective_at") <= stamp("generated_at") <= now < deadline:
        raise ValueError("Master source chronology or target deadline invalid")
    if now - stamp("source_effective_at") > timedelta(minutes=30):
        raise ValueError("Master helper inputs are stale")
    if stamp("target_deadline") != deadline:
        raise ValueError("Master helper target deadline differs from official preflight")
    if (meta["scope"] != "private_research"
            or meta["production_release_enabled"] is not False):
        raise ValueError("Unexpected master research model contract")


def run(root, output, target, deadline, token):
    # Import master-owned routines only after its dependencies are installed.
    from fpl_vortex_core.ingestion.official_team_feed import ROUTES, coherent_pair, fetch
    from fpl_vortex_core.publishing import player_statistics as ps, remaining_season as rs
    from fpl_vortex_core.publishing import team_statistics as ts

    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    if revision != MASTER_SHA:
        raise ValueError("Unreviewed master helper revision")
    if not token:
        raise ValueError("FPL_DATA_READ_TOKEN required")
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    pair = dict(zip(ROUTES, coherent_pair(fetch), strict=True))
    research = rs.build(root, load=pair.__getitem__)
    meta = research["metadata"]
    validate_metadata(meta, target=target, deadline=deadline, now=datetime.now(timezone.utc))
    events = {}
    stats = ps.capture(live_load=pair.__getitem__, settled_sink=events)
    observed = json.loads(ps.canonical(stats))
    clubs = ts.build(root, json.loads(pair["bootstrap-static/"][0]),
                     json.loads(pair["fixtures/"][0]), events, stats, research,
                     history_load=lambda route: fetch(
                         route, max_source_age=int(ts.HISTORY_AGE.total_seconds())))
    now = datetime.now(timezone.utc)
    validate_metadata(meta, target=target, deadline=deadline, now=now)
    packet = project(observed, clubs, meta["season"], target, now)
    if datetime.fromisoformat(packet["preview_deadline"]) != deadline:
        raise ValueError("Master observation and forecast deadlines differ")
    if packet["settled_gameweeks"] != meta["settled_gameweeks"]:
        raise ValueError("Master observation and forecast settled weeks differ")
    if not packet["players"]:
        raise ValueError("Empty master player observation")
    profile = output / "profile"
    materialize_source(profile, token)
    _, design, voice = verified_source(profile)
    tokens, faces = load_profile(profile / "design_system/premium_4k"), font_css(profile / "design_system/premium_4k")
    for kind in ("market", "review", "numbers", "broadcast"):
        render_theme(kind, tokens, faces)
    settings(read_profile(profile / "configs/voice_narration.yaml"))
    rs.export(research, output / "remaining_season")
    receipt = rs.verify(output / "remaining_season")
    validate_metadata(receipt, target=target, deadline=deadline, now=datetime.now(timezone.utc))
    packet.update(graphics=design, voice=voice, master_commit=revision,
                  production_release_enabled=False,
                  prediction_status="research_only_not_selected_v3")
    (output / "observations.json").write_text(json.dumps(packet, allow_nan=False) + "\n")
    print(f"Master helper ran locally: GW{target}–38; {len(packet['players'])} players, "
          f"{len(packet['clubs'])} clubs. Research model: {meta['player_model']}. "
          "No master repository write, release, or video upload.")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target", type=int, required=True)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    deadline = datetime.fromisoformat(args.deadline.replace("Z", "+00:00"))
    if deadline.utcoffset() is None:
        parser.error("Deadline must have a timezone")
    run(args.master_root.resolve(), args.output.resolve(), args.target, deadline,
        os.environ.get("FPL_DATA_READ_TOKEN"))


if __name__ == "__main__":
    main()
