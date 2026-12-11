import json
import subprocess

import pytest

from day3 import short_video
from day3.publish_private import validate_master


@pytest.fixture
def planning_data():
    rows = [
        {"id": 10, "team": 1, "web_name": "Alex", "ep_next": "7.1", "selected_by_percent": "25",
         "status": "a", "cost_change_event": 1, "now_cost": 90},
        {"id": 20, "team": 2, "web_name": "Sam", "ep_next": "5", "selected_by_percent": "4.5",
         "status": "a", "cost_change_event": -2, "now_cost": 70},
        {"id": 30, "team": 3, "web_name": "Blank", "ep_next": "8", "selected_by_percent": "2",
         "status": "a", "cost_change_event": 0, "now_cost": 65},
    ]
    teams = [{"id": i, "name": name} for i, name in enumerate(("Home Club", "Away Club", "Blank Club"), 1)]
    fixtures = [{"id": 50, "event": 15, "kickoff_time": "2026-12-12T15:00:00Z",
                 "team_h": 1, "team_a": 2, "team_h_difficulty": 2, "team_a_difficulty": 4}]
    return {"elements": rows, "teams": teams}, fixtures


def test_beat_claims_use_fixture_eligibility_and_verified_market_values(planning_data):
    beats, change = short_video.build_beats(*planning_data, 15, "ROLL", "Wildcard")
    assert "Alex · 7.1 projected points" in beats[0]
    assert "Sam · 4.5% owned" in beats[1]
    assert "FDR 2/5 · Home Club" in beats[2]
    assert change == "-0.2m"
    assert "0 transfers planned" in beats[4]
    assert "Wildcard" not in str(beats)


def test_short_encodes_native_vertical_media(planning_data, tmp_path, monkeypatch):
    async def fake_speech(path, text):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "anoisesrc=duration=0.85:amplitude=0.4:seed=42", str(path)], check=True)

    monkeypatch.setattr(short_video, "_speak", fake_speech)
    for dirname in ("MP4", "DATA"):
        (tmp_path / dirname).mkdir()
    bootstrap, fixtures = planning_data
    snapshot = {"_bootstrap": bootstrap, "_short_fixtures": fixtures, "next_gw": 15}
    result, thumb = short_video.render_short({"DAY3_EVIDENCE": snapshot, "OUTPUT_ROOT": tmp_path}, "ROLL", None)
    assert thumb.is_file()
    assert validate_master(result, short=True)["duration"] <= 60
    metadata = json.loads((tmp_path / "DATA" / "day3_short_metadata.json").read_text())
    assert len(metadata["title"]) <= 70
