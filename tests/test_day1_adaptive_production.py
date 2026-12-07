import unittest
from datetime import datetime, timezone

from test_day1_adaptive import snap, match, finished, NOW
from test_day1_player_hero import example
from vortex.day1_engine.production import (
    review_observation, provisional_headline, provisional_close,
    adapt_provisional_pitch, upload_revision,
)
from vortex.day1_player_hero import analyze_for_episode, render, narration
from vortex.day1_preflight import select_review


def payload(matches, *, at=NOW, locked=False, points=2):
    live = [dict(id=i, stats={"total_points": points}) for i in range(1,16)]
    source = snap(matches, at=at, locked=locked, live=live).data
    for player in source["bootstrap"]["elements"]:
        player["web_name"] = "Player " + str(player["id"])
    picks = [dict(element=i, position=i, multiplier=2 if i==1 else 1 if i<=11 else 0)
             for i in range(1,16)]
    return dict(gw=1, status="FINAL" if locked else "LIVE/PARTIAL",
                bootstrap=source["bootstrap"],fixtures=source["fixtures"],live=source["live"]["1"],
                picks=dict(picks=picks,entry_history=dict(event=1,points=99,rank=20,overall_rank=30,
                    event_transfers_cost=4,bank=4,value=1000)),
                history={"current":[]}, provenance={k:{"retrievedAt":at.isoformat()} for k in
                    ("bootstrap","fixtures","live","picks","history")})


class ProductionAdaptiveTests(unittest.TestCase):
    def test_pre_match_and_live_admission(self):
        for fixture in (match(1), match(1,started=True,minutes=25)):
            data=payload([fixture, match(2,event=2)])
            self.assertEqual(select_review(data["bootstrap"], data["fixtures"], now=NOW)[3],"LIVE/PARTIAL")

    def test_provisional_uses_live_multipliers_not_unsettled_history(self):
        data=payload([match(1,started=True,minutes=25)])
        observation=review_observation(data)
        self.assertEqual(observation["mode"],"LIVE")
        self.assertEqual(observation["history_view"]["points"],20)
        self.assertIsNone(observation["history_view"]["overall_rank"])
        self.assertEqual(data["picks"]["entry_history"]["points"],99)
        self.assertIn("20 provisional points",provisional_headline(observation))
        self.assertIn("0 fixtures at full time, 1 not yet complete",provisional_headline(observation))
        self.assertIn("Player 1 and Player 2",provisional_close(observation,lambda i:f"Player {i}"))
        html=adapt_provisional_pitch("<script>render(PY_LIVE_DATA);</script>",observation)
        self.assertIn("OBSERVED NET PTS",html)
        self.assertIn("NOT SETTLED",html)
        self.assertIn('"remaining_count": 1',html)
        with self.assertRaisesRegex(ValueError,"render anchor"):
            adapt_provisional_pitch("<html></html>",observation)

    def test_missing_points_or_invalid_squad_never_becomes_zero(self):
        data=payload([match(1)])
        data["live"]["elements"][14]["stats"].pop("total_points")
        with self.assertRaisesRegex(ValueError,"Live points missing"):
            review_observation(data)
        data=payload([match(1)])
        data["picks"]["picks"][14]["position"]=1
        with self.assertRaisesRegex(ValueError,"distinct positions"):
            review_observation(data)

    def test_snapshot_identity_ignores_retrieval_time_and_separates_revisions(self):
        from datetime import timedelta
        a=review_observation(payload([match(1)],points=2))
        b=review_observation(payload([match(1)],at=NOW+timedelta(minutes=5),points=2))
        c=review_observation(payload([match(1)],points=3))
        self.assertEqual(a["revision"],b["revision"])
        self.assertNotEqual(a["revision"],c["revision"])
        key=upload_revision("a"*40,a["revision"],"LIVE/PARTIAL")
        self.assertEqual(key,upload_revision("a"*40,b["revision"],"LIVE/PARTIAL"))
        self.assertNotEqual(key,upload_revision("a"*40,c["revision"],"LIVE/PARTIAL"))
        self.assertNotEqual(key,upload_revision("a"*40,a["revision"],"FINAL"))
        with self.assertRaisesRegex(ValueError,"Invalid Day 1"):
            upload_revision("a"*40,"bad","FINAL")

    def test_hero_status_preserves_layout_and_does_not_invent_players(self):
        boot, fixtures, live = example()
        boot["events"][0].update(finished=False,data_checked=False)
        fixtures[0].update(finished=False,started=True,minutes=30)
        report=analyze_for_episode(boot,fixtures,live,8,review_status="LIVE/PARTIAL")
        self.assertTrue(report["status_only"])
        self.assertEqual(report["players"],[])
        self.assertIn("0 verified full-time results",narration(report,[]))
        html=render(report,[],{},"")
        self.assertIn("Player profiles not yet verified",html)
        self.assertIn("3840px",html)
        self.assertIn("window.__seek",html)
        with self.assertRaises(ValueError):
            analyze_for_episode(boot,fixtures,live,8,review_status="FINAL")

    def test_final_blank_hero_and_finalized_review(self):
        boot, _, live=example()
        report=analyze_for_episode(boot,[],live,8,review_status="FINAL")
        self.assertTrue(report["blank_gameweek"])
        self.assertFalse(report["provisional"])
        self.assertIn("no assigned fixtures",narration(report,[]))
        data=payload([finished(1)],locked=True)
        observation=review_observation(data)
        self.assertTrue(observation["score_locked"])
        self.assertEqual(observation["history_view"]["overall_rank"],30)
        self.assertEqual(adapt_provisional_pitch("locked art",observation),"locked art")

    def test_blank_review_has_consistent_final_brief(self):
        from vortex.day1_brief import build_brief
        data=payload([],locked=True,points=0)
        data["picks"]["entry_history"]["points"]=0
        data["history"]["current"]=[dict(data["picks"]["entry_history"])]
        data["adaptive"]=review_observation(data)
        self.assertEqual(build_brief(data,next_gw=2,now=NOW)["status"],"FINAL")

    def test_legacy_notebook_uses_canonical_public_endpoint(self):
        from pathlib import Path
        source=(Path(__file__).resolve().parents[1]/"1_final_day1.py").read_text()
        self.assertIn('url = f"{FPL_API_BASE}{path}"',source)
        self.assertNotIn('url = f"{FPL_API_BASE}{path}{sep}_vx=',source)


@unittest.skipUnless(
    __import__("os").environ.get("DAY1_VERIFY_RYAN_AUDIO") == "1",
    "Actual Ryan network synthesis requires the explicit locked-runtime step",
)
class ActualRyanRuntimeTests(unittest.TestCase):
    """Non-publishing live synthesis of contextual production narration.

    Use the exact notebook TTS implementation and voice profile, not a mock
    or substitute voice. Fixture inputs are synthetic regression scenarios.
    This verifies audio runtime, not a complete five-scene video.
    """

    def test_actual_contextual_ryan_audio(self):
        import array
        import ast
        import asyncio
        import importlib
        import inspect
        import math
        from pathlib import Path
        import subprocess
        import shutil
        import sys
        import tempfile

        for executable in ("ffmpeg", "ffprobe"):
            self.assertIsNotNone(shutil.which(executable), executable + " is required for real Ryan audio QA")
        source = Path(__file__).resolve().parents[1] / "1_final_day1.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        assignments = {"VOICE", "MOODS"}
        functions = {
            "vx_tts_profile", "_vx_edge_tts_supports_boundary_option",
            "vx_load_edge_tts", "vx_edge_tts_stream", "vx_media_duration",
        }
        nodes = [
            node for node in ast.walk(tree)
            if (
                isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id in assignments
                        for target in node.targets)
            ) or (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name in functions
            )
        ]
        self.assertEqual(len(nodes), len(assignments) + len(functions))
        ns = {
            "_vx_asyncio": asyncio, "_vx_importlib": importlib,
            "_vx_inspect": inspect, "_vx_sys": sys, "subprocess": subprocess,
        }
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])),
                     str(source), "exec"), ns)
        self.assertEqual(ns["VOICE"], "en-GB-RyanNeural")
        importlib.import_module("edge_tts")  # require installed production dependency

        cases = (
            ("live", payload([match(1, started=True, minutes=25)]), "analysis"),
            ("blank", payload([], points=0), "warning"),
        )
        with tempfile.TemporaryDirectory(prefix="day1-ryan-qa-") as directory:
            for label, review, mood in cases:
                with self.subTest(mode=label):
                    observation = review_observation(review)
                    script = provisional_headline(observation) + " " + provisional_close(
                        observation, lambda player_id: "Player " + str(player_id)
                    )
                    audio, words = asyncio.run(asyncio.wait_for(
                        ns["vx_edge_tts_stream"](script, ns["vx_tts_profile"](mood)),
                        timeout=90,
                    ))
                    self.assertGreater(len(audio), 4096)
                    self.assertGreater(len(words), 8)
                    starts = [word["start"] for word in words]
                    self.assertEqual(starts, sorted(starts))
                    self.assertTrue(all(math.isfinite(word["start"]) and
                                        math.isfinite(word["duration"]) and
                                        word["start"] >= 0 and word["duration"] > 0
                                        for word in words))
                    spoken = " ".join(word["text"] for word in words).lower()
                    for required in ("gameweek", "provisional", "substitutions"):
                        self.assertRegex(spoken, r"\b" + required + r"\b")
                    target = Path(directory) / (label + ".mp3")
                    target.write_bytes(audio)
                    seconds = ns["vx_media_duration"](target)
                    self.assertTrue(math.isfinite(seconds) and 1 < seconds < 90)
                    self.assertLessEqual(max(w["start"] + w["duration"] for w in words),
                                         seconds + 0.5)
                    decoded = subprocess.run(
                        ["ffmpeg", "-v", "error", "-i", str(target), "-f", "s16le",
                         "-ac", "1", "-ar", "16000", "pipe:1"],
                        capture_output=True, check=True, timeout=30,
                    ).stdout
                    samples = array.array("h")
                    samples.frombytes(decoded)
                    if sys.byteorder != "little":
                        samples.byteswap()
                    self.assertGreater(len(samples), 16000)
                    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
                    self.assertGreater(rms, 50, "Decoded narration must not be silent")
                    print(f"Ryan runtime {label}: {seconds:.2f}s, {len(words)} word boundaries, "
                          f"{len(audio)} MP3 bytes, decoded non-silent audio; no publishing")
