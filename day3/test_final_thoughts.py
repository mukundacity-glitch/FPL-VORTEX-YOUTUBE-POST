from dataclasses import replace

import pytest

from day3.final_thoughts import CHAPTERS, build_episode, official_inputs
from day3.final_thoughts_render import draw_card, fit_narration


def episode(gw, prefix):
    positions = ["GK"] * 2 + ["DEF"] * 5 + ["MID"] * 5 + ["FWD"] * 3
    elements = [{"id": i, "team": (i - 1) // 3 + 1, "web_name": f"{prefix}{i}", "status": "a",
                 "yellow_cards": 4 if i == 4 else 0} for i in range(1, 16)]
    elements[3].update(status="d", news="Training assessed on Friday", chance_of_playing_next_round=50)
    teams = [{"id": i, "name": f"Club {i}"} for i in range(1, 6)]
    fixtures = [{"id": 1, "event": gw, "team_h": 1, "team_a": 2, "kickoff_time": "scheduled"},
                {"id": 2, "event": gw, "team_h": 2, "team_a": 3, "kickoff_time": "scheduled"}]
    snapshot = {"next_gw": gw, "_bootstrap": {"elements": elements, "teams": teams}, "_short_fixtures": fixtures}
    rows = [{"player_id": i, "position": pos, "final_gameweek_xpts": i / 2}
            for i, pos in enumerate(positions, 1)]
    bench = {2: 4, 6: 1, 7: 2, 12: 3}
    starters = [row for row in rows if row["player_id"] not in bench]
    model = {"bank": 1.3, "free_transfers": 1, "squad_state_fresh": True, "actionable": True,
             "recommended_lineup": starters,
             "bench_order": [dict(row, bench_order=bench[row["player_id"]])
                             for row in rows if row["player_id"] in bench],
             "captain_rankings": list(reversed(starters)),
             "sell_candidates": [{"player_id": i, "verdict": "HOLD"} for i in range(1, 16)]}
    return snapshot, model


@pytest.mark.parametrize(("gw", "prefix"), [(4, "Alpha"), (17, "Beta")])
def test_complete_chapters_use_current_squad(gw, prefix, tmp_path):
    snapshot, model = episode(gw, prefix)
    chapters, ids = build_episode(snapshot, model, plan="ROLL", rank=12001)
    assert tuple(chapter.title for chapter in chapters) == CHAPTERS
    assert len(chapters[2].rows) == 15
    assert len(chapters[4].rows) == 5
    assert len(chapters[5].rows) == 15
    assert f"GW{gw + 1} · 2 projected free transfers" in chapters[-1].rows
    assert f"{prefix}9" in chapters[0].narration
    assert ids == set(range(1, 16))
    for index, chapter in enumerate(chapters):
        draw_card(tmp_path / f"{index}.png", gw, chapter, chapter.narration)


def test_chip_transfer_and_late_news():
    snapshot, model = episode(17, "Club")
    chapters, ids = build_episode(snapshot, model, plan="NEITHER", chip="Wildcard")
    assert "Wildcard planned" in chapters[0].rows
    assert all("projected free transfers" not in row for row in chapters[-1].rows)
    transfer, _ = build_episode(snapshot, model, plan="TRANSFER", moves=[(1, 2), (3, 4)])
    assert "4 point hit" in transfer[-1].rows
    old = official_inputs(snapshot["_bootstrap"], snapshot["_short_fixtures"], 17, ids)
    snapshot["_bootstrap"]["elements"][3]["status"] = "i"
    assert old != official_inputs(snapshot["_bootstrap"], snapshot["_short_fixtures"], 17, ids)


def test_compresses_narration_without_dropping_rows():
    snapshot, model = episode(17, "Beta")
    chapters, _ = build_episode(snapshot, model, plan="ROLL")
    chapters = [replace(chapter, narration="long", concise="short") for chapter in chapters]
    result = fit_narration(chapters, lambda _, text: text, lambda text: 150 if text == "long" else 20)
    assert len(result) == 7
    assert all(text == "short" for text, _, _ in result)
    with pytest.raises(ValueError, match="cannot fit"):
        fit_narration(chapters, lambda _, text: text, lambda _: 150)


def test_blank_and_double_gameweek_captain_rows():
    snapshot, model = episode(12, "Double")
    chapters, _ = build_episode(snapshot, model, plan="ROLL")
    captain_rows = chapters[4].rows
    assert any("Club 1 / Club 3" in row for row in captain_rows)
    assert all("Double15" not in row for row in captain_rows)


def test_rejects_overlength_finished_media(monkeypatch):
    from day3 import publish_private

    probe = {
        "width": 3840, "height": 2160, "codec": "h264", "fps": "60/1",
        "pixel_format": "yuv420p", "color": ["bt709"] * 3, "audio_codec": "aac",
        "audio_sample_rate": 48000, "audio_bit_rate": 224_000, "duration": 720.01,
    }
    monkeypatch.setattr(publish_private, "_probe_video", lambda _: probe)
    with pytest.raises(RuntimeError, match="duration"):
        publish_private.validate_master(None, max_duration=720)
    probe["duration"] = 720
    assert publish_private.validate_master(None, max_duration=720) == probe


def test_sealed_episode_rejects_late_news_before_delivery(tmp_path):
    from datetime import datetime, timedelta, timezone

    from day3.live_evidence import VERSION, SourceChanged
    from day3.verify_evidence import finalize_evidence_bundle, verify_bundle

    snapshot, model = episode(17, "Beta")
    _, ids = build_episode(snapshot, model, plan="ROLL")
    bootstrap, fixtures = snapshot["_bootstrap"], snapshot["_short_fixtures"]
    now = datetime.now(timezone.utc)
    deadline = (now + timedelta(hours=1)).isoformat()
    bootstrap["events"] = [{"id": 17, "deadline_time": deadline}]
    snapshot.update(version=VERSION, cutoff=now.isoformat(), deadline=deadline, fixtures=fixtures,
                    frozen_endpoint_hash="fixture", source_hash="fixture")
    snapshot["final_thoughts"] = {
        "player_ids": sorted(ids), "input_state": official_inputs(bootstrap, fixtures, 17, ids),
    }
    data, video = tmp_path / "DATA", tmp_path / "MP4"
    data.mkdir()
    video.mkdir()
    script = data / "news.txt"
    script.write_text("Beta4 is flagged.", encoding="utf-8")
    (video / "FINAL_THOUGHTS_COMBINED.mp4").write_bytes(b"fixture")
    finalize_evidence_bundle({
        "DAY3_EVIDENCE": snapshot, "OUTPUT_ROOT": tmp_path,
        "vx_export_narration_scripts": lambda **_: [script],
    })
    sources = {"/bootstrap-static/": bootstrap, "/fixtures/": fixtures}
    verify_bundle(tmp_path, sources.__getitem__)
    bootstrap["elements"][3]["news"] = "A later update changes the availability outlook"
    with pytest.raises(SourceChanged, match="Final Thoughts changed"):
        verify_bundle(tmp_path, sources.__getitem__)


def test_raw_fixture_feed_stays_outside_notebook_globals(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from day3 import run_notebook, verify_evidence

    raw = [{"id": 1, "team_h_difficulty": 3}]
    snapshot = {
        "next_gw": 17, "deadline": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "_short_fixtures": raw,
    }
    shell = SimpleNamespace(user_ns={})

    def notebook_cell(*args, **kwargs):
        assert "_short_fixtures" not in shell.user_ns["DAY3_EVIDENCE"]
        return SimpleNamespace(error_before_exec=None, error_in_exec=None)

    def finalize(namespace, **kwargs):
        assert namespace["DAY3_EVIDENCE"]["_short_fixtures"] == raw

    shell.run_cell = notebook_cell
    monkeypatch.setenv("DAY3_FORMAT", "legacy")
    monkeypatch.delenv("DAY3_PREFLIGHT_GW", raising=False)
    monkeypatch.delenv("DAY3_PREFLIGHT_DEADLINE", raising=False)
    monkeypatch.delenv("DAY3_RECOVERY_GW", raising=False)
    monkeypatch.setattr(run_notebook, "capture_evidence", lambda **_: snapshot)
    monkeypatch.setattr(run_notebook, "_prepare_code_cells", lambda _: [(3, "pass")])
    monkeypatch.setattr(run_notebook, "_install_colab_compatibility", lambda: None)
    monkeypatch.setattr(run_notebook.InteractiveShell, "instance", lambda: shell)
    monkeypatch.setattr(run_notebook, "FrozenFPL", lambda _: SimpleNamespace(
        installed=nullcontext, verify=lambda: None,
    ))
    monkeypatch.setattr(verify_evidence, "finalize_evidence_bundle", finalize)
    run_notebook.run_notebook(tmp_path / "fixture.ipynb")


def test_existing_benching_graphic_carries_through_at_native_size(tmp_path):
    from PIL import Image

    from day3.final_thoughts_render import NATIVE_HOLD_SECONDS, NATIVE_SLIDES, existing_graphics

    image = tmp_path / "benching_dilemma_scene_4k.png"
    Image.new("RGB", (3840, 2160)).save(image)
    graphics = existing_graphics({name: image for name in NATIVE_SLIDES.values()})
    assert graphics[5] == image
    snapshot, model = episode(17, "Beta")
    chapters, _ = build_episode(snapshot, model, plan="ROLL")
    def measure_with(native):
        return fit_narration(chapters, lambda _index, _text: image, lambda _: 10, native)

    before, after = measure_with(()), measure_with(graphics)
    assert after[5][2] == before[5][2] + NATIVE_HOLD_SECONDS
    assert after[1][2] == before[1][2]
