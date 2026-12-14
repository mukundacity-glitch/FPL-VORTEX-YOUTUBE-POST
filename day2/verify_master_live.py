"""Credential-free, non-publishing test of the actual Day 2 input pipeline."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from . import shared
from .master import stage_master, load_edition
from .math_alignment import live as presentation
from .model.fdr.live import generate
from .common import write_json_atomic


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("master_directory", type=Path)
    args = parser.parse_args()
    if os.environ.get("VORTEX_DAY2_CANONICAL_REQUIRED") != "1":
        raise RuntimeError("Canonical production gate required")
    with TemporaryDirectory(prefix="day2-master-smoke-") as directory:
        root = Path(directory)
        boot = shared.get_json("https://fantasy.premierleague.com/api/bootstrap-static/")
        fixtures = shared.get_json("https://fantasy.premierleague.com/api/fixtures/")
        season, gw, _ = shared.edition(boot, fixtures, datetime.now(timezone.utc))
        write_json_atomic(root / "bootstrap.json", boot)
        write_json_atomic(root / "fixtures.json", fixtures)
        player_path = root / "players.json"
        os.environ.update(DAY2_SHARED_ROOT=str(root),
                          VORTEX_DAY2_PLAYER_EDITION=str(player_path),
                          VORTEX_DAY2_FDR_DIR=str(root / "fdr"))
        stage_master(args.master_directory, player_path, gw)
        edition = load_edition(boot, fixtures, gw)
        assert edition["forecast_recomputed"] is False
        assert edition["consumer_scope"] == "day2_research_estimates"
        # No market key, private notebook, Drive state or YouTube calls.
        os.environ.pop("ODDS_API_KEY", None)
        generate(root / "fdr", root / "cache", gw, validated_v3=load_edition)
        frames = presentation(boot, fixtures)
        weekly = {(r["player_id"], r["gameweek"]): r
                  for r in edition["tables"]["player_gameweek"]}
        for pid, player in frames.players.items():
            for i, week in enumerate(frames.weeks):
                assert player.points[i] == weekly[pid, week]["analytical_xpts"]
            row = weekly[pid, gw]
            assert player.next_minutes == row["expected_minutes"]
            assert player.start_probability == row["start_any_probability"]
            assert (player.xg, player.xa) == (row["expected_goals"], row["expected_assists"])
        assert frames.players and frames.ratings
        print("PASS verified Day 2 canonical edition:", season, "GW", gw,
              len(frames.players), "complete player horizons;",
              len(frames.ratings), "verified team-fixture ratings;",
              "master run", edition["master_run_id"], flush=True)


if __name__ == "__main__":
    main()
