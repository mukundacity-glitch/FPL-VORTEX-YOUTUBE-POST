import hashlib
import json

import pytest

from day2.buy_evidence import build_buy_cards, buy_script, recent_matches
from day2.expert_shortlist import decision_brief


def fx(fid, gw, day, club=1, opponent=2, finished=True):
    return {"id": fid, "event": gw, "team_h": club, "team_a": opponent,
            "kickoff_time": f"2026-08-{day:02}T19:00:00Z", "finished": finished,
            "finished_provisional": False}


def row(pid, appearances, *, starts, xg, pts=2):
    return {"id": pid, "stats": {"minutes": sum(m for _, m in appearances), "starts": starts,
             "total_points": pts, "goals_scored": 0, "assists": 0, "expected_goals": xg,
             "expected_goal_involvements": xg},
             "explain": [{"fixture": fid, "stats": [{"identifier": "minutes", "value": mins}]}
                         for fid, mins in appearances]}


def staged(tmp_path):
    # Synthetic only. Player's brief must use the verified files, not headline stats.
    fixtures = [fx(1, 1, 2), fx(2, 2, 4), fx(3, 2, 5), fx(4, 4, 9, finished=False),
                fx(5, 4, 10, 2, 1, False), fx(6, 6, 13, finished=False)]
    boot = {"teams": [{"id": 1, "name": "North Club"}, {"id": 2, "name": "South Club"}],
            "elements": [{"id": 7, "now_cost": 54, "team": 1, "element_type": 4,
                          "first_name": "Example", "second_name": "Forward", "web_name": "Forward",
                          "total_points": 999, "expected_goals": "10", "selected_by_percent": "3.7",
                          "status": "a", "chance_of_playing_next_round": None}]}
    history = {"1": [row(7, [(1, 25)], starts=0, xg="0.3")],
               "2": [row(7, [(2, 65), (3, 70)], starts=1, xg="0.2", pts=5)],
               "3": [row(7, [], starts=0, xg=0, pts=0)]}
    hashes = {}
    for name, value in {"bootstrap": boot, "fixtures": fixtures, "history": history}.items():
        raw = json.dumps(value).encode()
        (tmp_path / f"{name}.json").write_bytes(raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
    return {"files": hashes, "finished_gameweeks": [1, 2, 3], "next_gameweek": 4,
            "hub_revision": "a" * 40, "source_snapshot_at": "2026-08-08T10:00:00Z"}


def test_dynamic_buy_narration_keeps_observations_separate(tmp_path):
    manifest = staged(tmp_path)
    card = build_buy_cards(tmp_path, manifest, [7])[7]
    e = card["observed_buy_evidence"]
    assert e["price_m"] == 5.4
    assert e["settled_totals"]["total_points"] == 7
    assert e["ownership_pct"] == 3.7
    assert e["last_appearance_totals"]["minutes"] == 160
    assert e["last_appearance_totals"]["starts"] is None  # cannot guess which 60+ outing was a start
    assert e["last_appearance_totals"]["expected_goals"] is None  # cannot divide a weekly xG total
    assert len(e["last_appearances"]) == 3
    assert len(e["upcoming_by_gameweek"]) == 5
    assert len(e["upcoming_by_gameweek"][0]["matches"]) == 2
    assert e["upcoming_by_gameweek"][1]["matches"] == []
    assert e["observed_value_rank"] is None
    script = " ".join(b["spoken"] for b in card["draft_narration"])
    assert "5.4 million" in script and "999" not in script
    assert "started" not in script and "expected goals" not in script
    assert "South Club at home and South Club away" in script
    assert "No fixture is currently listed" in script
    assert "four-point hit" in script


def test_five_played_not_five_rows_and_authentic_starts():
    fixtures = {i: fx(i, i, i+1) for i in range(1, 8)}
    h = {str(i): [row(7, [(i, 0 if i == 6 else 65)], starts=int(i in {2, 3}), xg=0.1)]
         for i in range(1, 8)}
    selected = recent_matches(h, fixtures, 7)
    assert [r["gameweek"] for r in selected] == [2, 3, 4, 5, 7]
    assert sum(r["starts"] for r in selected) == 2


def test_modified_archive_file_is_refused(tmp_path):
    m = staged(tmp_path)
    (tmp_path/"history.json").write_text("{}")
    with pytest.raises(ValueError, match="history checksum"):
        build_buy_cards(tmp_path, m, [7])


def test_buy_draft_cannot_become_a_verdict(tmp_path):
    cards = build_buy_cards(tmp_path, staged(tmp_path), [7])
    candidate = {"player_id": 7, "name": "Example Forward", "club": "North Club", "price_m": 5.4,
                 "position_id": 4, "contested": False, "sparse_evidence": False}
    research = {"kind": "day2_expert_shortlist", "draft_only": True, "season": "2026-27", "gameweek": 4,
                "deadline_utc": "2026-08-10T11:00:00Z", "hub_revision": "a"*40,
                "verified_experts": 12, "active_experts": 3, "roster_target_met": False,
                "sections": {"buy": [candidate], "sell": [candidate], "avoid": []}}
    brief = decision_brief(research, buy_cards=cards)
    assert brief["can_publish"] is False and brief["forecast_ready"] is False
    assert brief["sections"]["buy"][0]["vortex_verdict"] is None
    assert "draft_narration" not in brief["sections"]["sell"][0]
    assert "### Opening" in buy_script(brief)
