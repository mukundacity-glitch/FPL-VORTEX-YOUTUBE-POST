import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pytest

from day2.expert_discovery import COLUMNS, discover
from day2.expert_shortlist import CALL_COLS, ROSTER_COLS, build_shortlist, decision_brief

NOW = datetime(2026, 12, 21, 18, tzinfo=timezone.utc)
REVISION = "a" * 40


def sheet(path, fields, records):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    return path


@pytest.fixture
def stage(tmp_path):
    root = tmp_path / "staged"
    root.mkdir()
    payload = json.dumps({
        "teams": [{"id": 1, "short_name": "ONE"}],
        "elements": [{"id": i, "first_name": "Player", "second_name": str(i),
                      "team": 1, "now_cost": 55, "element_type": 3} for i in range(1, 16)],
    }).encode()
    (root / "bootstrap.json").write_bytes(payload)
    manifest = {"generated_at": "2026-12-21T16:00:00Z", "source_snapshot_at": "2026-12-21T15:55:00Z",
                "target_deadline": "2026-12-26T11:00:00Z", "hub_revision": REVISION,
                "embedded_forecast_admitted": False, "files": {"bootstrap": hashlib.sha256(payload).hexdigest()},
                "season": "2026-27", "next_gameweek": 17}
    (root / "data_manifest.json").write_text(json.dumps(manifest))
    return root


def expert(i):
    return {"expert_id": f"expert-{i}", "display_name": f"Expert {i}", "verified": "yes",
            "profile_urls": f"https://x.com/Expert{i}"}


def call(i=1, pid=1, **changes):
    return {"expert_id": f"expert-{i}", "player_id": str(pid), "season": "2026-27", "gameweek": "17",
            "action": "buy", "conviction": "firm", "condition": "", "reviewed": "yes",
            "source_url": f"https://x.com/Expert{i}/status/1234", "source_locator": "post",
            "published_at": "2026-12-21T13:00:00Z", "observed_at": "2026-12-21T17:00:00Z", **changes}


def build(tmp_path, stage, cases, experts=None):
    roster = sheet(tmp_path/"experts.csv", ROSTER_COLS, experts or [expert(i) for i in range(1, 4)])
    calls = sheet(tmp_path/"calls.csv", CALL_COLS, cases)
    return build_shortlist(roster, calls, stage, now=NOW)


def test_100_experts_three_sections_rank_and_no_padding(tmp_path, stage):
    experts = [expert(i) for i in range(1, 106)]
    records = [call(1, pid) for pid in range(1, 16)]
    records += [call(2, 12, conviction="conditional", condition="if fit")]
    records += [call(2, 2, action="sell"), call(3, 2, action="avoid")]
    result = build(tmp_path, stage, records, experts)
    assert result["verified_experts"] == 105
    assert result["active_experts"] == 3
    assert result["roster_target_met"]
    assert len(result["sections"]["buy"]) == 10
    assert result["sections"]["buy"][0]["player_id"] == 12
    assert result["sections"]["buy"][0]["conditional"] == 1
    contested = result["sections"]["buy"][2]
    assert contested["player_id"] == 2 and contested["contested"]
    assert contested["experts_with_a_call"] == 3
    assert len(result["sections"]["sell"]) == len(result["sections"]["avoid"]) == 1
    assert result["sections"]["sell"][0]["sparse_evidence"]
    brief = decision_brief(result)
    assert not brief["can_publish"] and not brief["forecast_ready"]
    assert brief["sections"]["sell"][0]["vortex_verdict"] is None
    assert "source_audit" not in brief and "support" not in brief["sections"]["buy"][0]


def test_latest_call_and_withdrawal_are_deterministic(tmp_path, stage):
    old = call(1)
    new = call(1, action="sell", published_at="2026-12-21T14:00:00Z")
    retracted = call(2, action="withdraw", published_at="2026-12-21T15:00:00Z")
    records = [old, new, old, call(2), retracted, call(3, reviewed="no"),
               call(3, gameweek="16"), call(3, observed_at="2026-12-26T13:00:00Z")]
    first = build(tmp_path, stage, records)
    second = build(tmp_path, stage, records[::-1])
    assert first["sections"] == second["sections"]
    assert first["source_audit"] == second["source_audit"]
    assert first["sections"]["buy"] == []
    assert first["sections"]["sell"][0]["support"] == 1
    assert first["skipped_records"]["after_cutoff"] == 1


@pytest.mark.parametrize("change,message", [
    ({"source_url": "https://x.com/another/status/12"}, "author"),
    ({"source_url": "https://youtu.be/n9NbeORLdYg"}, "timecode"),
    ({"source_url": "https://x.com/Expert1"}, "actual post"),
    ({"conviction": "conditional"}, "explicit condition"),
    ({"player_id": "200"}, "canonical player"),
    ({"published_at": "2026-12-21T13:00:00"}, "timezone"),
])
def test_refuses_unverifiable_call(tmp_path, stage, change, message):
    with pytest.raises(ValueError, match=message):
        build(tmp_path, stage, [call(**change)])


def test_refuses_ambiguous_tie_and_stale_input(tmp_path, stage):
    with pytest.raises(ValueError, match="conflicting"):
        build(tmp_path, stage, [call(), call(action="sell")])
    with pytest.raises(ValueError, match="stale"):
        build_shortlist(tmp_path/"experts.csv", tmp_path/"calls.csv", stage,
                        now=datetime(2026, 12, 22, tzinfo=timezone.utc))
    (stage/"bootstrap.json").write_text("{}")
    with pytest.raises(ValueError, match="checksum"):
        build(tmp_path, stage, [call()])


def test_no_key_public_discovery_and_error_isolation(tmp_path):
    conf = sheet(tmp_path/"sources.csv", COLUMNS, [
        {"source_id": "channel", "kind": "youtube", "locator": "UC72QokPHXQ9r98ROfNZmaDw"},
        {"source_id": "podcast", "kind": "rss", "locator": "https://example.test/pod.xml"},
        {"source_id": "bad", "kind": "rss", "locator": "https://example.test/bad.xml"},
    ])

    def fetch(url):
        if "channel_id=" in url:
            return b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A preview</title><published>2026-12-21</published><link rel="alternate" href="https://www.youtube.com/watch?v=good"/></entry></feed>'
        if url.endswith("pod.xml"):
            return b'<rss><channel><item><title>Episode</title><enclosure url="https://example.test/episode.mp3" type="audio/mpeg"/></item></channel></rss>'
        raise OSError("provider error, do not save this string")

    result = discover(conf, fetch=fetch)
    assert len(result["items"]) == 2
    assert {i["review_status"] for i in result["items"]} == {"to_review"}
    assert result["failures"] == {"bad": "OSError"}


def test_colab_notebook_has_only_valid_unexecuted_python_cells():
    nb = json.loads((Path(__file__).resolve().parents[1]/"expert_tracker.ipynb").read_text())
    assert nb["nbformat"] == 4 and nb["cells"]
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            compile("".join(cell["source"]), "<colab cell>", "exec")


def test_hold_section_does_not_turn_hold_into_buy_or_override_sell(tmp_path, stage):
    result = build(tmp_path, stage, [call(1, action="hold"), call(2, action="sell")])
    assert not result["sections"]["buy"]
    assert result["sections"]["hold"][0]["contested"]
    assert result["sections"]["sell"][0]["contested"]
    brief = decision_brief(result, hold_cards={1: {"draft_narration": [{"spoken": "Private hold only"}]}})
    assert brief["sections"]["hold"][0]["draft_narration"][0]["spoken"] == "Private hold only"
    assert "draft_narration" not in brief["sections"]["sell"][0]
    assert not brief["can_publish"]


def test_sell_draft_stays_private_and_does_not_touch_other_sections(tmp_path, stage):
    result = build(tmp_path, stage, [call(1, action="sell"), call(2, action="buy")])
    brief = decision_brief(result, sell_cards={1: {"draft_narration": [{"spoken": "Private sell draft"}]}})
    assert brief["sections"]["sell"][0]["draft_narration"][0]["spoken"] == "Private sell draft"
    assert brief["sections"]["sell"][0]["vortex_verdict"] is None
    assert "draft_narration" not in brief["sections"]["buy"][0]
    assert not brief["can_publish"]
