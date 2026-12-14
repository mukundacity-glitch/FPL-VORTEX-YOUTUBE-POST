from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from vortex.day1_media import _duration, _probe, preserve_player_card_holds
from vortex.day1_transfer_outlook import CARD_SETTLE_SECONDS, build_outlook, market_briefing, narration, render, comparison_plan, extended_narration
from vortex.day1_title import early_thoughts_title, select_title_hook


def example(price_watch=None):
    elements = [
        dict(id=i, web_name=f"Player {i}", team=1, element_type=4 if i % 2 else 2,
             now_cost=45 + i, form=str(i / 2), status="a",
             transfers_in_event=20000 - 1300 * i if i <= 6 else i,
             transfers_out_event=100 * i if i <= 6 else 12000 + 1400 * (i - 6))
        for i in range(1, 13)
    ]
    elements.append(dict(elements[0], id=13, transfers_out_event=None))
    bootstrap = dict(events=[dict(id=11, is_next=True)], elements=elements,
                     teams=[dict(id=1, name="Example Town"), dict(id=2, name="Example City")],
                     element_types=[dict(id=4, singular_name="Forward", singular_name_short="FWD"),
                                    dict(id=2, singular_name="Defender", singular_name_short="DEF")])
    fixtures = [dict(id=61, event=11, team_h=1, team_a=2)]
    return build_outlook(bootstrap, fixtures, 11, datetime(2026, 11, 14, tzinfo=timezone.utc), price_watch=price_watch)


def market_price_example():
    return example(dict(
        status="Official forecast available", next_update_at="2026-11-15T00:00:00Z",
        seconds_until_update=21456, timing_source="official_api",
        risers=[dict(id=i, progress=112.6-i, expected_progress=(71 if i == 5 else 121.5-i)) for i in range(1,7)],
        fallers=[dict(id=i, progress=-130.6+i, expected_progress=-140.2+i) for i in range(7,13)],
    ))


class TransferOutlookTests(unittest.TestCase):
    def test_ranked_six_per_side_and_narration_maps_exactly_to_rows(self):
        board = example()
        self.assertEqual([p["id"] for p in board["in"]], list(range(1, 7)))
        self.assertEqual([p["id"] for p in board["out"]], list(range(12, 6, -1)))
        self.assertEqual(board["out"][0]["net"], 12 - 20400)
        speech, beats = narration(board, lambda p: p["name"])
        self.assertEqual(len(beats), 6)
        self.assertEqual({b["row"] for b in beats}, {"out-10", "out-11", "out-12", "in-1", "in-2", "in-3"})
        self.assertIn("separate totals", speech)
        self.assertIn("cheaper than", speech)
        self.assertNotIn("managers are selling", speech)
        assets = dict.fromkeys(range(1, 13), ("", ""))
        html = render(board, [], assets, [], "")
        self.assertIn("18,700", html)
        self.assertIn("-20,388", html)
        self.assertEqual(html.count('<tr id='), 12)

    def test_expanded_market_has_four_names_and_timestamped_source(self):
        board = market_price_example()
        self.assertEqual([len(board[g]) for g in ("in","out","risers","fallers")], [6,6,5,5])
        speech, beats = market_briefing(board, lambda player: f"named_{player['id']}_only")
        self.assertEqual([b["row"] for b in beats], ["in-1","out-12","rise-2","fall-7"])
        self.assertEqual(re.findall(r"named_(\d+)_only", speech), ["1","12","2","7"])
        self.assertLess(len(speech.split()), 200)
        for beat in beats:
            self.assertTrue(beat["text"].startswith(beat["anchor"]))
        html = render(board, [], {}, [], "")
        for visible in ("TRANSFER IN", "TRANSFER OUT", "PRICE RISERS", "PRICE FALLERS",
                        "+111.6%", "Est. +120.5%", '<td class="price-trend">↑',
                        '<td class="price-trend">↓', "+£0.1m", "−£0.1m",
                        "05:57:36 at capture", "00:00 UK", "Net GW transfers", ">Watch</td>"):
            self.assertIn(visible, html)
        self.assertEqual(html.count('<tr id='), 22)
        self.assertIn("width:100.00%", html)
        missing = example()
        self.assertNotIn("at capture", render(missing, [], {}, [], ""))
        self.assertIn("No verified forecast", market_briefing(missing, lambda p: p["name"])[0])

    def test_market_reasons_use_only_live_facts_for_current_candidates(self):
        board = market_price_example()
        buy, sell = board["in"][0], board["out"][0]
        buy.update(price=6.4, season_points=72, form=6.6, element={"penalties_order": 1, "selected_by_percent": "26"})
        sell.update(price=7.1, goals=8, element={"expected_goals": "5.70", "selected_by_percent": "31"})
        board["fallers"][0] = dict(sell, expected_progress=-118.2)
        board["gameweek"] = 16
        calls = []
        fixtures = [dict(id=i, event=i, finished=i < 7) for i in range(1,8)]
        def load_history(pid):
            calls.append(pid)
            return {"history": [dict(fixture=i, round=i, minutes=(90 if pid == buy["id"] else 85 if i < 6 else 59),
                                total_points=(8 if i <= 3 else 1) if pid == buy["id"] else (17 if i == 6 else 2),
                                expected_goals=".70" if i <= 3 else ".20", expected_assists="0",
                                was_home=i <= 3)
                                for i in range(1,8)]}
        speech, beats = market_briefing(board, lambda p:p["name"], fixtures=fixtures, fetch_history=load_history)
        self.assertEqual(calls, [buy["id"], sell["id"]])
        self.assertEqual([b["row"] for b in beats[:2]], [f"in-{buy['id']}", f"out-{sell['id']}"])
        for expected in ("first for club penalties", "6.6 points per match", "90 minutes per match",
                         "11.2 season points per million", "8.0 at home versus 1.0 away"):
            self.assertIn(expected, beats[0]["text"])
        for expected in ("8 goals from 5.70 expected goals", "latest haul was 17 points",
                         "85 to 59", "2.10 to 0.60", "price-drop signal"):
            self.assertIn(expected, beats[1]["text"])
        self.assertNotIn("Jackson", speech)
        self.assertNotIn("Calvert-Lewin", speech)

    def test_no_penalty_or_minutes_trend_inferred_from_missing_data(self):
        board = market_price_example()
        player = board["in"][0]
        player["element"] = {"penalties_order": 2}
        def fail(pid):
            raise OSError("history unavailable")
        speech, beats = market_briefing(board, lambda p:p["name"],
                                       fixtures=[dict(id=1, event=1, finished=True)], fetch_history=fail)
        self.assertNotIn("first for club penalties", speech)
        self.assertNotIn("completed fixtures", speech)
        self.assertIn("transfers in", beats[0]["text"])
        self.assertIn("transfers out", beats[1]["text"])

    def test_market_briefing_passes_the_actual_notebook_sentence_gate(self):
        source = (Path(__file__).resolve().parents[1] / "1_final_day1.py").read_text(encoding="utf-8")
        start = source.index("_scene_sentence_sets={}")
        end = source.index("# Cell 0 controls which shared scenes", start)
        gate = compile(source[start:end], "Day 1 production sentence gate", "exec")
        base = market_price_example()
        def price_rows(player, state, sign):
            if state == "empty":
                return []
            progress = None if state == "unquantified" else sign * 115
            return [dict(player, expected_progress=progress, progress=progress)]
        for rise in ("empty", "unquantified", "quantified"):
            for fall in ("empty", "unquantified", "quantified"):
                for incoming in (False, True):
                    for outgoing in (False, True):
                        with self.subTest(rise=rise, fall=fall, incoming=incoming, outgoing=outgoing):
                            board = dict(base, risers=price_rows(base["risers"][0], rise, 1),
                                         fallers=price_rows(base["fallers"][0], fall, -1))
                            if not incoming:
                                board["in"] = []
                            if not outgoing:
                                board["out"] = []
                            speech, beats = market_briefing(board, lambda p: p["name"])
                            exec(gate, {"re": re, "scripts": {"02_fdr": speech}})
                            self.assertEqual(len(beats), 4)
                            self.assertEqual(speech.count("Price forecasts are not guarantees."),
                                             int(rise != "empty" or fall != "empty"))

    def test_rewritten_market_uses_ordered_anchors_and_confirmed_history(self):
        board = example()
        for p in board["out"]:
            p["chance"] = 75
        speech, beats = extended_narration(board, lambda p:p["name"],
            history={12:{"weeks":3, "xgi":.42}}, current_state={"free_transfers":0,"bank":.4})
        self.assertEqual([p["anchor"] for p in beats], [
            "The first sale","The first buy","The second sale","The second buy","The third sale","The third buy"])
        self.assertIn("0.42 expected goal involvements",speech)
        self.assertIn("0 free transfers and 0.4 million pounds in the bank", speech)
        self.assertNotIn("buy him now", speech)
        self.assertEqual(len(set(b["row"] for b in beats)),len(beats))
        sentences = [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", speech) if s.strip()]
        self.assertEqual(len(sentences),len(set(sentences)))

    def test_shared_availability_passes_production_sentence_check(self):
        board = example()
        for player in board["out"][:3]:
            player.update(status="d", chance=75, form=2)
        for player in board["in"][:3]:
            player.update(form=4)
        for compact in (False, True):
            with self.subTest(compact=compact):
                speech, beats = narration(board, lambda p: p["name"], compact=compact)
                sentences = [re.sub(r"\s+", " ", s.strip().lower())
                             for s in re.split(r"(?<=[.!?])\s+", speech) if s.strip()]
                self.assertEqual(len(sentences), len(set(sentences)))
                self.assertEqual(speech.count("75 percent chance of playing"), 3)
                self.assertEqual(len(beats), 6)
                self.assertTrue(all(beat["text"].startswith(beat["anchor"]) for beat in beats))

    def test_missing_activity_does_not_generate_fake_rows_or_cues(self):
        board = dict(example(), **{"in": [], "out": []})
        text, beats = narration(board, lambda p: p["name"])
        self.assertEqual(beats, [])
        self.assertIn("no official transfer activity", text)
        self.assertIn("No qualifying transfers", render(board, [], {}, [], ""))

class EarlyThoughtsTitleTests(unittest.TestCase):
    def test_dynamic_sell_hook_from_snapshot(self):
        hook = example()["title_hook"]
        self.assertEqual(hook["player_id"],12)
        self.assertEqual(early_thoughts_title(11,hook),"Time to Sell Player 12? | FPL GW11 Early Thoughts")
        with self.assertRaises(ValueError):
            early_thoughts_title(12,hook)

    def test_gross_sales_not_net_rank_and_dynamic_buy(self):
        players = [dict(id=1,name="Jackson",net=-100,out=500,incoming=400,**{"in":400}),
                   dict(id=2,name="Other",net=-200,out=300,**{"in":100})]
        self.assertEqual(early_thoughts_title(15,select_title_hook(players,15)),
                         "Time to Sell Jackson? | FPL GW15 Early Thoughts")
        buyers=[dict(id=3,name="Palmer",net=200,out=10,**{"in":210})]
        self.assertEqual(early_thoughts_title(16,select_title_hook(buyers,16)),
                         "Time to Buy Palmer? | FPL GW16 Early Thoughts")

    def test_missing_evidence_and_long_names(self):
        self.assertTrue(early_thoughts_title(38).endswith("FPL GW38 Early Thoughts"))
        hook=dict(gameweek=15,action="sell",name="X"*100,transfers_in=0,transfers_out=10)
        self.assertLessEqual(len(early_thoughts_title(15,hook)),70)
        self.assertNotIn("Sell",early_thoughts_title(15,dict(hook,name="Jackson",transfers_in=11)))


class DynamicComparisonTests(unittest.TestCase):
    def test_short_comparisons_hold_after_bars_and_keep_measured_words(self):
        def phrase_span(words, phrase, **_options):
            word = next(word for word in words if word["text"] == phrase)
            return word["start"], word["duration"]

        with TemporaryDirectory() as work:
            audio = Path(work) / "comparisons.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=4", str(audio)], check=True)
            words = [dict(text=text, start=start, duration=.3) for text, start in
                     [("First", .5), ("Sale", 1.0), ("Second", 2.0), ("Buy", 3.0)]]
            original = dict(audio=str(audio), duration=_duration(_probe(audio)), words=words)
            adjusted = preserve_player_card_holds(original, ("First", "Second"),
                phrase_span=phrase_span, settle_seconds=CARD_SETTLE_SECONDS, fps=10)

            first, sale, second, buy = adjusted["words"]
            self.assertEqual(first, words[0])
            self.assertEqual(sale, words[1])
            self.assertAlmostEqual(buy["start"] - second["start"], 1.0)
            self.assertGreaterEqual(second["start"] - first["start"] - CARD_SETTLE_SECONDS, 4.1)
            self.assertGreaterEqual(adjusted["duration"] - second["start"] - CARD_SETTLE_SECONDS, 4.1)
            self.assertIs(preserve_player_card_holds(adjusted, ("First", "Second"),
                phrase_span=phrase_span, settle_seconds=CARD_SETTLE_SECONDS, fps=10), adjusted)

    def test_no_fixed_player_names_and_actual_price_delta(self):
        board=example()
        html=render(board, [], dict.fromkeys(range(1,13),("","")), [], "")
        self.assertIn('data-row="out-12"',html)
        self.assertIn('Same-position alternatives',html)
        self.assertIn('List-price difference',html)
        self.assertIn('Rank unavailable',html)
        self.assertIn('Verify selling price',html)
        self.assertNotIn('Jackson',html)
        self.assertIn('Player 12',html)


class SpokenMarketCardTests(unittest.TestCase):
    def test_player_card_tracks_measured_names_including_alternatives_and_hides_for_handoff(self):
        from vortex.day1_transfer_outlook import player_card_cues
        board = example()
        board["replacements"] = [dict(board["in"][0], id=99, name="João Pedro")]
        normalize = lambda s: " ".join(re.findall(r"[a-z0-9]+", s.lower().replace("ã", "a")))
        words = [{"text": w, "start": i / 2} for i, w in enumerate(
            "First Player 12 then João Pedro then Player 12 Now let's see Player 3".split())]
        cues = player_card_cues(words, board, [], 10, name_for=lambda row: row["name"], normalize=normalize)
        self.assertEqual(cues, [{"player":12, "start": .5, "end":2},
                                {"player":99, "start":2, "end":3.5},
                                {"player":12, "start":3.5, "end":4.5}])

    def test_full_name_wins_over_nested_surname_without_a_spurious_switch(self):
        from vortex.day1_transfer_outlook import player_card_cues
        board = example()
        board["in"][0]["name"] = "Alex Smith"
        board["in"][1]["name"] = "Smith"
        words = [{"text": name, "start": i} for i, name in enumerate("Alex Smith then Smith".split())]
        self.assertEqual(player_card_cues(words, board, [], 5, name_for=lambda p: p["name"],
                                         normalize=lambda name: name.lower()),
                         [{"player":1,"start":0,"end":3},{"player":2,"start":3,"end":5}])

    def test_crop_compensation_matches_final_intro_geometry_and_leaves_clear_lane(self):
        from vortex.day1_transfer_outlook import market_card_fit

        right, top, sx, sy = market_card_fit()
        self.assertAlmostEqual(sy, 876/930, places=6)
        self.assertAlmostEqual(right, 6.96583, places=4)
        self.assertAlmostEqual(top, 27.73620, places=4)
        card_left = 100 - right - 33.8*sx
        # Existing left padding is 116px at 3840px; editorial lane ends at 57vw.
        self.assertGreater(card_left, 57+116/3840*100)
        self.assertLess(top+59*sy, 90)

    def test_card_style_is_shared_and_unspoken_players_are_not_added(self):
        from unittest.mock import patch
        board = example()
        board["in"][0]["element"]["selected_by_percent"] = "15.2"
        assets = dict.fromkeys(range(1, 13), ("", ""))
        with patch("vortex.day1_spotlight.broadcast_fonts", return_value=""):
            html = render(board, [], assets, [], "", player_cues=[{"player":1, "start":1, "end":4}])
        self.assertIn('class="intro-premium-card" id="market-player-1"', html)
        self.assertIn('15.2%', html)
        self.assertIn('main.with-spoken-player{width:57vw}', html)
        self.assertNotIn('id="market-player-2"', html)
        self.assertIn('intro-premium-card{position:absolute;right:4.3vw;top:28vh;width:33.8vw;min-height:59vh', html)


class ComparisonPlanTests(unittest.TestCase):
    def test_net_seller_with_gross_inflows_is_not_a_buy_alternative(self):
        board = example()
        seller = board["out"][0]
        board["in"].insert(0, seller)

        plan = comparison_plan(board)
        self.assertEqual([p["id"] for side, _, p, _ in plan if side == "in"], [2, 1, 3])
        self.assertFalse(any(other is seller for side, _, _, other in plan if side == "out"))

    def test_gross_sales_headline_is_covered_even_outside_first_three_net(self):
        board=example()
        board["title_hook"]=dict(board["title_hook"], player_id=7,name="Player 7")
        plan=comparison_plan(board)
        self.assertEqual(plan[0][2]["id"],7)
        for side,_,p,other in plan:
            if other:
                self.assertEqual(p["position"],other["position"])
                self.assertNotEqual(p["id"],other["id"])
        _,beats=narration(board,lambda p:p["name"])
        self.assertEqual([b["row"] for b in beats],[f"{side}-{p['id']}" for side,_,p,_ in plan])


class ApprovedEarlyThoughtsTests(unittest.TestCase):
    def test_independent_price_and_transfer_categories_and_fall_only_hook(self):
        from vortex.day1_title import market_categories, price_change, opening_question
        players = [dict(id=1,name="A",net=20,out=1,price_change=2,**{"in":21}),
                   dict(id=2,name="B",net=0,out=5,price_change=-1,**{"in":5}),
                   dict(id=3,name="C",net=2,out=100,price_change=None,**{"in":102})]
        groups = market_categories(players)
        self.assertEqual([groups[key][0]["id"] for key in ("rise","fall","in","out")], [1,2,3,3])
        hook = select_title_hook(players,15)
        self.assertEqual(early_thoughts_title(15,hook), "Time to Sell B? | FPL GW15 Early Thoughts")
        self.assertEqual(opening_question(15,hook), "Time to sell B?")
        self.assertIsNone(price_change(True))
        self.assertIsNone(price_change("nan"))

    def test_position_metrics_missing_not_zero_and_replacement_screen(self):
        from vortex.day1_early_thoughts import focus_metrics, focus_screen
        board = example()
        p = board["out"][0]
        p["element"]["clean_sheets"] = 3
        p["element"]["defensive_contribution"] = 12
        self.assertIn(("Clean sheets",3.0,0), focus_metrics(p))
        self.assertIn(("Expected goals conceded",None,2), focus_metrics(p))
        candidate = next(row for row in board["in"] if row["position"] == p["position"])
        page = focus_screen(p,[candidate],{},"out")
        self.assertIn("Same-position alternatives",page)
        self.assertIn(candidate["name"],page)
        self.assertIn("—",page)

