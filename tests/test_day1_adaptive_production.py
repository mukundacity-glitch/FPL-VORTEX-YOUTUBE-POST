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
