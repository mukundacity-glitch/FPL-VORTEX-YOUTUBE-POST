"""Regression coverage for the distinct final market board and measured cues."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from day2.test_ownership_attack import fixture, NOW
from day2.ownership_attack import build_market, packet, CATEGORIES
from day2.final_transfer_desk import final_board, rank_board, script, render, validate_cues, player_opinion


def sample():
    boot, fixtures, forecasts = fixture()
    seed = deepcopy(boot["elements"][0])
    for pid in range(8, 16):
        boot["elements"].append(dict(seed, id=pid, web_name=f"Player {pid}",
                                     first_name="Alexander", second_name=f"Long-Player-Surname-{pid}"))
    for p in boot["elements"]:
        pid = p["id"]
        p.update(transfers_in_event=1000-pid, transfers_out_event=pid*10,
                 price_change_percent=pid, price_change_projections=[
                     dict(offset=0, projected_percent=pid, likelihood=min(pid,5))],
                 total_points=70+pid, form="6.6", goals_scored=7, assists=2,
                 expected_goals="7.65", expected_assists="1.2", minutes=900,
                 selected_by_percent="26.5", status="a", penalties_order=1, points_per_game="5.1")
        forecasts[pid] = SimpleNamespace(points=(4.6,4,4,4,4), total=lambda weeks:sum((4.6,4,4,4,4)[:weeks]),
                                         next_fixture_count=1, next_minutes=82, start_probability=.95, xg=.5, xa=.2)
    fixtures.extend(dict(id=i,event=15+i,team_h=1,team_a=2) for i in range(3,6))
    ratings = {(f["id"],1):{"overall_fdr":2.5} for f in fixtures}
    recent = {p["id"]:[dict(gw=gw,total_points=3 if gw<15 else 20,minutes=80,
                           goals_scored=0 if gw<15 else 3,assists=0,expected_goals=.2 if gw<15 else 2.24)
                         for gw in range(11,16)] for p in boot["elements"]}
    return build_market(boot,fixtures,forecasts,16,now=NOW,ratings=ratings,recent=recent)


class TransferDeskTests(TestCase):
    def test_distinct_nine_and_rank_separation(self):
        market = sample()
        board = final_board(market,16)
        self.assertEqual([len(board["actions"][k]) for k in CATEGORIES],[3,3,3])
        self.assertEqual(len({p["id"] for p in board["featured"]}),9)
        self.assertEqual([p["id"] for p in board["actions"]["BUY"]],[1,2,3])
        self.assertEqual([p["id"] for p in board["actions"]["SELL"]],[15,14,13])
        self.assertEqual([p["id"] for p in board["actions"]["HOLD"]],[12,11,10])
        rank = rank_board(packet(market=market,protect=[],strict=[],eo_status="",target=16,footer="",exposure_label="EO"))
        self.assertFalse(rank["featured"])
        self.assertFalse(any(rank["actions"].values()))

    def test_statistics_and_real_cue_gate(self):
        board = final_board(sample(),16)
        speech, anchors = script(board)
        self.assertEqual(len(anchors),9)
        self.assertEqual(speech.count("Verdict:"),9)
        self.assertIn("Last gameweek: 20 points",speech)
        self.assertIn("20.60",speech)
        self.assertIn("95 percent start chance",speech)
        self.assertIn("Positive price-rise signal",speech)
        cues = list(range(4,49,5))
        self.assertEqual(validate_cues(board,cues,49),cues)
        with self.assertRaises(ValueError):
            validate_cues(board,cues,110)
        with self.assertRaises(ValueError):
            validate_cues(board,[4]*9,49)
        with self.assertRaises(ValueError):
            validate_cues(board,cues[:-1],49)
        html = render(board,cues,49,lambda _:{},"","","")
        self.assertEqual(html.count('class="feature"'),9)
        self.assertEqual(html.count('class="row"'),9)
        self.assertIn("xG / 90",html)
        self.assertIn("LAST GW xG",html)
        self.assertIn("PEN ORDER",html)
        self.assertIn("GW16 AWA (H) · 2.5",html)
        self.assertNotIn("DAY 2 RECAP",html)
        self.assertNotIn("VIDEO 3/3",html)

    def test_missing_candidates_and_forecast_do_not_fabricate(self):
        market = sample()
        for k in CATEGORIES:
            market["pools"][k] = []
        board = final_board(market,16)
        speech, anchors = script(board)
        self.assertFalse(anchors)
        self.assertIn("no distinct verified market candidates",speech)
        self.assertIn("NO DISTINCT VERIFIED CANDIDATES",render(board,[],10,lambda _:{},"","",""))

    def test_opinion_must_match_current_player(self):
        p = {"id": 12}
        wrong = {"players":[{"id":13}],"author":"Expert","decision":"considering a sale"}
        right = dict(wrong, players=[{"id":12}])
        with patch("day2.editorial.decisions",return_value=[wrong]):
            self.assertEqual(player_opinion(16,p),"")
        with patch("day2.editorial.decisions",return_value=[right]):
            self.assertIn("Expert",player_opinion(16,p))
