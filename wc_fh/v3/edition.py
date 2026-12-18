"""Hub-first V3 predictions and FDR display values from one checked episode."""
from functools import partial
from pathlib import Path
import hashlib
import json
import os

from .model import forecast, stage4b, stage4c
from .model.live_observations import capture_observations
from .model.fdr.live import generate
from .master import MASTER_COMMIT, MODEL, validate_edition
from .ratings import canonical_team_projection, load_fixture_ratings


def compute(directory):
    root = Path(directory)
    from hub_inputs import player_edition
    from .model.ingestion.official_team_feed import coherent_pair, fetch
    try:
        first, second = coherent_pair(fetch)
        boot, fixtures = json.loads(first[0]), json.loads(second[0])
        doc, inputs = player_edition(boot, fixtures)
        validate_edition(doc, boot, fixtures, doc["start_gameweek"])
        source = dict(bootstrap=boot, official_fixtures=fixtures)
        print("Verified MY-FPL-DATA input", doc["hub_digest"], flush=True)
    except (OSError, ValueError, KeyError, TypeError, EOFError) as exc:
        print("::warning::Hub unavailable or rejected. Using local V3:", type(exc).__name__)
        doc, source, inputs = local_inputs(root)
    directory = root/"ratings"
    generate(directory, root/"cache", doc["start_gameweek"],
             validated_v3=partial(validate_edition, doc))
    os.environ["VORTEX_WC_FH_FDR_DIR"] = str(directory)
    return (*bind(doc, source, inputs), source["official_fixtures"])


def bind(doc, source, inputs):
    gw = doc["start_gameweek"]
    boot, fixtures = source["bootstrap"], source["official_fixtures"]
    validate_edition(doc, boot, fixtures, gw)
    ratings = load_fixture_ratings(doc["season"], fixtures, range(gw, 39))
    if not ratings:
        raise ValueError("Missing local fixture ratings")
    teams = []
    for row in doc["tables"]["team_fixture"]:
        display = canonical_team_projection(row, ratings)
        for side in ("home", "away"):
            key = row["fixture_id"], row[side+"_team_id"]
            display["overall_fdr_"+side] = ratings[key]["overall_fdr"]
        teams.append(display)
    result = dict(doc, tables=dict(doc["tables"], team_fixture=teams),
                  roster=inputs["player_rows"], teams=boot["teams"],
                  player_history=inputs["gameweek_rows"])
    receipt = dict(season=doc["season"], start_gameweek=gw,
                   target_deadline=doc["deadline"], calculated_at=doc["calculated_at"],
                   forecast_sha256=hashlib.sha256(json.dumps(
                       result, sort_keys=True, allow_nan=False).encode()).hexdigest())
    return result, receipt, boot


def local_inputs(root):
    captured = capture_observations()
    source = captured["official"]
    prepared = stage4b.run(history_cache=root/"history", capture=lambda: captured)
    doc = stage4c.run_live_pipeline(
        history_cache=root/"history", prepare=lambda **_: prepared,
        predict=partial(forecast.calculate_predictions, notebook=None))
    doc.update(master_source_commit=MASTER_COMMIT, selected_player_model=MODEL,
               consumer_scope="day1_research_estimates")
    return doc, source, prepared["model_inputs"]
