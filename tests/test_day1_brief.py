"""Production opening contracts: facts, timing, privacy, integration and fallbacks."""
import ast
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from vortex.day1_intro_feature import choose_player, feature, last_six, league_rank
from vortex.day1_brief import (badge, build_brief, build_intro_agenda, build_opening, build_timeline,
                               caption_cues, datum, format_datum, render_brief)
from vortex.day1_media import _filter_graph
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 7, 0, tzinfo=timezone.utc)


def snapshot():
    # Explicit fixtures for offline regression only; never used in production.
    return dict(gw=9, status="FINAL",
        bootstrap={"events":[{"id":9,"finished":True,"data_checked":True,"average_entry_score":40},{"id":10}],
            "elements":[{"id":1,"web_name":"Test player","status":"a"}]},
        fixtures=[{"event":9,"finished":True,"team_h_score":1,"team_a_score":0}],
        picks={"entry_history":{"points":16},"picks":[
            {"element":1,"multiplier":2,"is_captain":True,"position":1},
            {"element":2,"multiplier":0,"position":12}]},
        history={"current":[{"event":8,"overall_rank":100},
            {"event":9,"points":16,"overall_rank":80,"rank":50,"event_transfers_cost":4}]},
        live={"elements":[{"id":1,"stats":{"total_points":8,"minutes":90}},
                          {"id":2,"stats":{"total_points":3,"minutes":20}}]},
        provenance={k:{"source":"Official FPL "+k,"retrievedAt":NOW.isoformat()}
                    for k in ("bootstrap","fixtures","picks","history","live")})


def cards(selected=("00_intro", "gw_review", "02_fdr", "03_projected_goals", "04_value_board")):
    return build_intro_agenda(selected,next_gw=10,review_gw=9,
        review_status="FINAL", review_segments=[{"id":x} for x in
            ("headline","editorial_squad_context","editorial_routes","editorial_verdict")])


class BriefFacts(unittest.TestCase):
    def build(self, data=None, **kw):
        return build_brief(data or snapshot(),next_gw=10,now=NOW,**kw)

    def test_actual_applied_points_hits_and_rank_direction(self):
        board=self.build()["scoreboard"]
        self.assertEqual(board["Before deductions"]["value"],16)
        self.assertEqual(board["After deductions"]["value"],12)
        self.assertEqual(board["Official GW points"]["value"],16)
        self.assertEqual(board["Rank movement"]["value"],20)
        self.assertEqual(board["Captain points (applied)"]["value"],16)
        self.assertEqual(board["Bench points (raw)"]["value"],3)
        self.assertTrue(all(x["freshnessStatus"]=="fresh" for x in board.values()))

    def test_transfer_cost_uses_official_picks_history_fallback(self):
        data=snapshot()
        data["history"]["current"][-1].pop("event_transfers_cost")
        data["history"]["current"][-1]["points"]=12
        data["picks"]["entry_history"].update(points=12,event_transfers_cost=4)
        board=self.build(data)["scoreboard"]
        self.assertEqual(board["Official GW points"]["value"],12)
        self.assertEqual(board["Before deductions"]["value"],16)
        self.assertEqual(board["After deductions"]["value"],12)
        self.assertEqual(board["Transfer cost"]["value"],4)
        self.assertEqual(board["Transfer cost"]["source"],"Official FPL picks")

    def test_mismatched_presenter_score_is_provisional_and_unverified(self):
        data=snapshot();data["history"]["current"][-1]["points"]=99
        brief=self.build(data)
        board=brief["scoreboard"]
        self.assertEqual(brief["status"],"PROVISIONAL")
        self.assertEqual(brief["scoreReconciliation"]["status"],"UNVERIFIED")
        self.assertIn("history_and_picks_points_disagree",
                      brief["scoreReconciliation"]["issues"])
        self.assertIn("official_points_do_not_match_applied_player_points",
                      brief["scoreReconciliation"]["issues"])
        self.assertEqual(board["Official GW points"]["value"],99)
        self.assertEqual(board["Official GW points"]["freshnessStatus"],"not_verified")
        self.assertEqual(board["Before deductions"]["value"],16)
        self.assertEqual(board["Before deductions"]["freshnessStatus"],"not_verified")
        self.assertEqual(board["After deductions"]["freshnessStatus"],"not_verified")
        self.assertEqual(board["Captain points (applied)"]["freshnessStatus"],"not_verified")

    def test_picks_and_history_score_disagreement_does_not_stop_the_brief(self):
        data=snapshot()
        data["history"]["current"][-1]["points"]=12
        data["picks"]["entry_history"]["points"]=16
        brief=self.build(data)
        self.assertEqual(brief["scoreReconciliation"]["status"],"UNVERIFIED")
        self.assertEqual(brief["scoreboard"]["Official GW points"]["value"],12)
        self.assertEqual(brief["scoreboard"]["Official GW points"]["dataStatus"],"PROVISIONAL")
        self.assertEqual(brief["scoreboard"]["After deductions"]["value"],12)
        self.assertEqual(brief["scoreboard"]["After deductions"]["freshnessStatus"],"not_verified")

    def test_authoritative_zero_transfer_cost_beats_stale_history_cost(self):
        data=snapshot()
        data["picks"]["entry_history"].update(points=16,event_transfers_cost=0)
        data["history"]["current"][-1].update(points=16,event_transfers_cost=4)
        board=self.build(data)["scoreboard"]
        self.assertEqual(board["Transfer cost"]["value"],0)
        self.assertEqual(board["Transfer cost"]["source"],"Official FPL picks")
        self.assertEqual(board["After deductions"]["value"],16)

    def test_effective_vice_captain_promotion_and_triple_captain(self):
        data=snapshot()
        data["picks"]["picks"][0]["multiplier"]=0
        data["picks"]["picks"][1].update(multiplier=2,is_vice_captain=True)
        data["history"]["current"][-1]["points"]=6
        data["picks"]["entry_history"]["points"]=6
        self.assertEqual(self.build(data)["scoreboard"]["Captain points (applied)"]["value"],6)
        data["picks"]["picks"][1]["multiplier"]=3
        data["history"]["current"][-1]["points"]=9
        data["picks"]["entry_history"]["points"]=9
        self.assertEqual(self.build(data)["scoreboard"]["Captain points (applied)"]["value"],9)

    def test_wrong_gameweek_is_rejected(self):
        data=snapshot();data["gw"]=10
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            self.build(data)

    def test_missing_official_event_is_not_guessed(self):
        data=snapshot();data["bootstrap"]["events"]=[]
        with self.assertRaisesRegex(ValueError,"official event"):
            self.build(data)

    def test_points_final_only_after_official_lock_and_all_matches(self):
        self.assertEqual(self.build()["status"],"FINAL")
        for field in ("finished","data_checked"):
            data=snapshot();data["bootstrap"]["events"][0][field]=False
            self.assertEqual(self.build(data)["status"],"PROVISIONAL")
        data=snapshot();data["fixtures"].append({"event":9,"finished":False})
        self.assertEqual(self.build(data)["status"],"PROVISIONAL")

    def test_missing_injury_is_not_labelled_fit(self):
        data=snapshot();data["bootstrap"]["elements"][0].pop("status")
        self.assertEqual(self.build(data)["players"][0]["fields"]["availability"]["freshnessStatus"],"unavailable")

    def test_missing_xpts_and_split_fdr_remain_unavailable(self):
        projections=self.build()["projections"]
        for key in ("xPts","attackFDR","defenceFDR","xMinutes"):
            self.assertIsNone(projections[key]["value"])
            self.assertEqual(projections[key]["freshnessStatus"],"unavailable")

    def test_forecast_requires_methodology_timestamp_and_matching_horizon(self):
        model={"value":6.2,"source":"VORTEX","retrievedAt":NOW.isoformat(),
               "gameweek":10,"methodologyVersion":"test-v1"}
        valid=self.build(forecasts={"xPts":model})["projections"]["xPts"]
        self.assertEqual(valid["dataStatus"],"MODEL ESTIMATE")
        self.assertEqual(valid["freshnessStatus"],"fresh")
        self.assertIn("test-v1",badge(valid))
        for field in ("methodologyVersion","retrievedAt","gameweek","source"):
            invalid=deepcopy(model);invalid.pop(field)
            self.assertNotEqual(self.build(forecasts={"xPts":invalid})["projections"]["xPts"]["freshnessStatus"],"fresh")

    def test_zero_is_valid_missing_is_not_zero(self):
        self.assertEqual(format_datum(datum(0,source="FPL",retrieved_at=NOW.isoformat(),gameweek=9,now=NOW)),"0")
        self.assertEqual(format_datum(datum(None)),"Unavailable")

    def test_missing_provenance_not_silently_verified(self):
        data=snapshot();data["provenance"]={}
        result=self.build(data)
        self.assertEqual(format_datum(result["scoreboard"]["Official GW points"]),"Not verified")
        self.assertNotIn("Data verified",badge(result["reviewSource"]))

    def test_stale_data_and_actual_eastern_timestamp(self):
        item=datum(12,source="FPL",retrieved_at=(NOW-timedelta(hours=2)).isoformat(),gameweek=9,now=NOW)
        self.assertEqual(item["freshnessStatus"],"stale")
        self.assertIn("Data may be stale",badge(item))
        self.assertIn("2026-11-06 17:00:00 EST -0500",badge(item))

    def test_future_naive_and_nonfinite_values_not_verified(self):
        for ts in ((NOW+timedelta(hours=1)).isoformat(),"2026-11-07T00:00:00",None):
            self.assertEqual(datum(3,source="FPL",retrieved_at=ts,gameweek=9,now=NOW)["freshnessStatus"],"not_verified")
        self.assertEqual(datum(float("nan"))["freshnessStatus"],"unavailable")

    def test_missing_personal_team_has_no_example_or_invented_result(self):
        data=snapshot();data.pop("picks");data.pop("history")
        result=self.build(data)
        self.assertFalse(result["personalTeamAvailable"])
        self.assertTrue(all(x["value"] is None for k,x in result["scoreboard"].items() if k!="Average score"))

    def test_serialized_ui_contains_no_private_entry_data(self):
        data=snapshot();data["entry"]={"id":123456,"email":"private@example.test","player_first_name":"Private"}
        result=json.dumps(self.build(data))
        for private in ("123456","private@example.test","player_first_name"):
            self.assertNotIn(private,result)

    def test_missing_dependency_stamp_invalidates_derived_points(self):
        data=snapshot();data["provenance"]["picks"].pop("retrievedAt")
        self.assertEqual(self.build(data)["scoreboard"]["Captain points (applied)"]["freshnessStatus"],"not_verified")

    def test_double_gameweek_requires_both_model_legs(self):
        data=snapshot();data["bootstrap"]["elements"][0]["team"]=1
        data["fixtures"] += [dict(id=i,event=10,team_h=1,team_a=2) for i in (101,102)]
        rows=[dict(player_id=1,gameweek=10,fixture_id=i,fixture_expected_points=4.2,
            expected_minutes=75,calculation_status="READY",model_version="test-v1",
            source_name="VORTEX test",forecast_timestamp=NOW.isoformat()) for i in (101,102)]
        complete=self.build(data,player_model_rows=rows)["players"][0]["fields"]
        self.assertEqual(complete["xPts"]["value"],8.4)
        self.assertEqual(complete["expectedMinutes"]["value"],150)
        partial=self.build(data,player_model_rows=rows[:1])["players"][0]["fields"]
        self.assertEqual(partial["xPts"]["freshnessStatus"],"unavailable")

    def test_missing_fixture_model_stays_unavailable_but_opponent_is_sourced(self):
        data=snapshot();data["bootstrap"]["elements"][0]["team"]=1
        data["bootstrap"]["teams"]=[dict(id=2,short_name="TST")]
        data["fixtures"].append(dict(id=101,event=10,team_h=1,team_a=2))
        fixture=self.build(data)["players"][0]["nextFixtures"][0]
        self.assertEqual(fixture["opponent"]["value"],"TST (H)")
        self.assertEqual(fixture["opponent"]["gameweek"],10)
        self.assertEqual(fixture["ratings"]["attack"]["freshnessStatus"],"unavailable")


class BriefProduction(unittest.TestCase):
    def test_new_agenda_uses_exact_current_headings_and_anchors(self):
        self.assertEqual([c["title"] for c in cards()], ["GAMEWEEK REVIEW","NUMBERS BEHIND THE POINTS",
            "PLAYERS AND FIXTURES", "MARKET OUTLOOK", "THE VALUE BOARD"])
        self.assertEqual([c["key"] for c in cards(("00_intro", "gw_review"))], ["review"])
        for c in cards():self.assertIn(c["anchor"].lower(),c["speech"].lower())

    def test_rewritten_intro_keeps_valid_facts_in_the_matching_cards(self):
        boot = {
            "events": [{"id": gw, "finished": True, "data_checked": True} for gw in (7, 8, 9)] +
                      [{"id": 10, "deadline_time": "2026-11-07T14:30:00Z"}],
            "elements": [{"id": 14, "web_name": "Sample Forward", "team": 1,
                          "selected_by_percent": "14.2", "now_cost": 76}],
            "teams": [{"id": 1, "name": "Example Town", "position": 2},
                      {"id": 2, "name": "Example City", "position": 1}],
        }
        boot["events"][2].update(average_entry_score=43, highest_score=118, top_element=14,
                                 top_element_info={"id": 14, "points": 15})
        brief = build_brief(snapshot(), next_gw=10, now=NOW)
        brief["headlineDilemma"] = "Time to sell Sample Forward?"
        hook = dict(gameweek=10, action="sell", player_id=14, name="Sample Forward")
        fixtures = [dict(id=i, event=i, finished=True) for i in (7, 8, 9)]
        history = [dict(fixture=i, round=i, total_points=2) for i in (7, 8, 9)]
        market = {"gameweek": 10, "title_hook": hook, "categories": {
            "in": [{"name": "Sample Buy", "in": 40}], "out": [{"name": "Sample Forward", "out": 30}]}}
        script, agenda = build_opening(
            brief, cards(), bootstrap=boot, fixtures=fixtures, hook=hook, history=history,
            fixture_board=[{"team": "Example Town", "average_fdr": 2.1},
                           {"team": "Example City", "average_fdr": 4.2}],
            fixture_weeks=[10, 11], market=market)
        self.assertIn("6 Fantasy Premier League points across the last 3 completed gameweeks", script)
        self.assertIn("Saturday at 9:30 a.m. Eastern time", script)
        self.assertIn("Example Town have the best run", script)
        self.assertIn("Sample Buy is the most transferred in", script)
        self.assertNotIn("free transfer", script)
        self.assertNotIn("£0.0", script)
        self.assertIn("Average 43", agenda[0]["subtitle"])
        self.assertIn("Sample Forward 15 pts", agenda[0]["subtitle"])
        self.assertIn("£7.6m", render_brief(brief, cards=agenda))
        seq = {"This is": 24, "Welcome": 30, "Let's review": 115, brief["headlineDilemma"]: 19}
        seq.update({c["anchor"]: 40 + 10*i for i, c in enumerate(agenda)})
        timing = build_timeline([], duration=118, phrase_span=lambda w, k, **kw: (seq[k], .4),
                                cards=agenda, extended=True, hook_question=brief["headlineDilemma"])
        self.assertEqual(timing["question"], 19)
        self.assertEqual(timing["handoff"], 117.5)

    def test_opening_cannot_be_disconnected_from_review(self):
        with self.assertRaisesRegex(ValueError,"directly"):
            build_intro_agenda(["00_intro"],next_gw=10)

    def test_actual_timing_enforced_without_speed_changes(self):
        sequence={"This is":3,"Welcome":6,"Let's review":24}
        sequence.update({c["anchor"]:9+i*3 for i,c in enumerate(cards())})
        lookup=lambda words,phrase,**kw:(sequence[phrase],.5)
        timeline=build_timeline([],duration=26,phrase_span=lookup,cards=cards())
        self.assertEqual(timeline["handoff"], 25.5)
        for duration in (0,41):
            with self.assertRaisesRegex(ValueError,"within 40 seconds"):
                build_timeline([],duration=duration,phrase_span=lookup,cards=cards())

    def test_html_escapes_news_and_handles_missing_data(self):
        result=build_brief(snapshot(),next_gw=10,now=NOW)
        altered=cards();altered[0]["subtitle"]='<script>alert(1)</script>'
        page=render_brief(result,cards=altered)
        self.assertIn('&lt;script&gt;',page)
        self.assertNotIn('<script>alert(1)',page)
        self.assertNotIn('vxFixtureGrid',page)
        self.assertIn('prefers-reduced-motion',page)
        self.assertIn('id="gameweek-review"',page)

    def test_caption_groups_keep_all_measured_words(self):
        words=[dict(text=str(i),start=i*.4,duration=.3) for i in range(20)]
        cues=caption_cues(words)
        self.assertEqual(' '.join(c["text"] for c in cues),' '.join(w["text"] for w in words))
        self.assertTrue(all(len(c["text"].split())<=8 for c in cues))

    def test_media_filter_never_concatenates_second_intro(self):
        args=dict(width=854,height=480,fps=Fraction(24),opening_duration=0,program_duration=60)
        graph=_filter_graph(**args,include_opening=False)
        self.assertNotIn('[0:',graph)
        self.assertNotIn('concat=n=2',graph)
        self.assertIn('[program_video]null[final_video]',graph)
        self.assertIn('concat=n=2',_filter_graph(**dict(args,opening_duration=8)))

    def test_production_uses_one_opening_and_preserves_review(self):
        source=(ROOT/'1_final_day1.py').read_text()
        self.assertEqual(source.count('INTRO = render_brief('),1)
        self.assertIn('"opening_policy": "gameweek_brief"',source)
        self.assertIn('review_uri=review_uri',source)
        self.assertIn('SCENE_RENDER_REVISIONS',source)
        self.assertIn('"brief_timeline": cfg.get("brief_timeline")',source)
        self.assertIn('if key == "00_intro":',source)
        self.assertIn('profile["rate"] = "+12%"',source)
        self.assertIn('make_audio(key, text, rate_override="+13%"',source)
        self.assertIn('el.classList.contains("reviewPanel")',source)
        self.assertIn('data.players.find(p=>Number(p.multiplier)>1)',source)
        self.assertIn('"retrievedAt": datetime.now(timezone.utc).isoformat()',source)



PNG = "data:image/png;base64,AAAA"


def _early_sample():
    elements = [
        dict(id=1, web_name="Differential", team=1, element_type=3, minutes=760,
             now_cost=95, selected_by_percent="4", status="i", news_added=NOW.isoformat(), news="Knock"),
        dict(id=2, web_name="Example Forward", team=1, element_type=4, minutes=710,
             now_cost=76, selected_by_percent="19.2", status="d", form="3.7",
             news_added=NOW.isoformat(), news="Knock, being assessed"),
        dict(id=3, web_name="Example Midfielder", team=2, element_type=3, minutes=900,
             now_cost=101, selected_by_percent="36.8", status="a", form="6.9"),
    ]
    events = [dict(id=i, finished=True, data_checked=True) for i in range(1, 10)]
    events.append(dict(id=10, is_next=True, deadline_time="2026-11-07T14:30:00Z"))
    fixtures = [dict(id=i, event=i, finished=True, kickoff_time=f"2026-10-{i+10:02}T13:30:00Z")
                for i in range(1, 10)]
    history = [dict(round=i, fixture=i, total_points=i-6, minutes=85) for i in range(1, 10)]
    teams = [dict(id=i, name=f"Club {i}", position=i) for i in range(1, 21)]
    return dict(elements=elements, events=events, teams=teams), fixtures, history


class EarlyThoughtsTests(unittest.TestCase):
    def test_dynamic_high_ownership_and_fresh_news(self):
        boot, _, _ = _early_sample()
        self.assertEqual(choose_player(boot, now=NOW)["id"], 2)
        boot["elements"][1].update(status="a", news_added="2026-09-01T00:10:00Z")
        self.assertEqual(choose_player(boot, now=NOW)["id"], 3)
        self.assertEqual(choose_player(boot, now=NOW, editorial={"opinions":[{"players":[2]}]})["id"], 2)
        for p in boot["elements"]:
            p["selected_by_percent"] = "4.99"
        self.assertIsNone(choose_player(boot, now=NOW))

    def test_chart_exact_last_six_and_double_keep_points_no_fabrication(self):
        boot, fixtures, hist = _early_sample()
        series = last_six(hist, boot["events"], fixtures, 9)
        self.assertEqual([(r["gw"], r["points"]) for r in series],
                         [(4,-2),(5,-1),(6,0),(7,1),(8,2),(9,3)])
        fixtures.append(dict(id=90, event=9, finished=True, kickoff_time="2026-10-20T13:30:00Z"))
        hist.append(dict(fixture=90, round=9, total_points=7, minutes=90))
        self.assertEqual([(r["gw"],r["points"]) for r in last_six(hist, boot["events"], fixtures, 9)][-2:],
                         [(9,3),(9,7)])
        self.assertEqual(last_six(hist+[hist[-1]], boot["events"], fixtures, 9), [])
        self.assertEqual(last_six(hist[-3:], boot["events"], fixtures, 9), [])

    def test_rank_uses_verified_order_or_distinct_results_and_requires_crest_to_display(self):
        boot, fixtures, hist = _early_sample()
        teams = {t["id"]: t for t in boot["teams"]}
        self.assertEqual(league_rank(teams, [], 1), (1, "LEAGUE POSITION"))
        for t in teams.values():
            t["position"] = 0
        played = [{"finished":True,"team_h":1,"team_a":2,"team_h_score":2,"team_a_score":0}]
        self.assertEqual(league_rank(teams, played, 1), (1, "POSITION BY MATCH RESULTS"))
        self.assertIsNone(league_rank(teams, played, 3))
        picked = choose_player(boot, now=NOW)
        f = feature(boot, fixtures, picked, hist, review=9, name_for=lambda v:v["name"], now=NOW)
        self.assertIsNone(f["rank"])
        self.assertNotIn("league", f["cues"])

    def test_voice_cues_and_scoped_html(self):
        boot, fixtures, hist = _early_sample()
        picked = choose_player(boot, now=NOW)
        f = feature(boot, fixtures, picked, hist, review=9, name_for=lambda v:v["name"], badge=PNG, photo=PNG, now=NOW)
        brief = build_brief(snapshot(), next_gw=10, now=NOW)
        brief["headlineDilemma"] = "Old question?"
        text, agenda = build_opening(brief, cards(), bootstrap=boot, fixtures=fixtures,
                                     hook={"gameweek":10}, live_feature=f)
        self.assertLess(len(text.split()), 105)
        self.assertEqual(text.count("Example Forward"), 1)
        self.assertEqual(len(f["bars"]), 6)
        self.assertNotIn("19.2", text)
        self.assertNotIn("7.6", text)
        self.assertIn("Across the last six games", text)
        for cue in f["cues"].values():
            self.assertIn(cue, text)
        seq = {"This is":17,"Welcome":19,"Let's review":31,brief["headlineDilemma"]:15}
        seq.update({c["anchor"]:21+i*2 for i,c in enumerate(agenda)})
        seq.update({p:1+i*3 for i,p in enumerate(f["cues"].values())})
        timeline = build_timeline([],duration=33,phrase_span=lambda _,k,**__: (seq[k],seq[k]+.5),
                                  cards=agenda,hook_question=brief["headlineDilemma"],feature_cues=f["cues"])
        self.assertEqual(timeline["feature"], {"player":1,"signal":4,"chart":7,"league":10})
        page = render_brief(brief, cards=agenda, timeline=timeline)
        self.assertEqual(page.count("19.2%"),1)
        self.assertEqual(page.count("£7.6m"),1)
        self.assertEqual(page.count('class="intro-bar-group"'),6)
        self.assertIn('data-position="1"',page)
        self.assertIn('FPL VORTEX <span>EARLY THOUGHTS</span>',page)

    def test_jersey_color_is_dynamic_and_only_applies_to_opening_popup(self):
        from vortex.day1_intro_feature import markup, player_card
        base = dict(name="Example player", club="Example Club", position="Forward",
                    news="", signal="Example signal", rank=None, bars=[])
        for team, expected in (("CHE","#1453a4"),("AVL","#781a40"),("LEE","#e3e8ec"),("MCI","#83bce3"),("UNKNOWN","#8095a8")):
            with self.subTest(team=team):
                data = dict(base, clubShort=team)
                _, popup, _, _ = markup(data, "")
                self.assertIn("#intro-player{--intro-jersey:"+expected+"}", popup)
                agenda = player_card(data, element_id="intro-review-player")
                self.assertNotIn("intro-jersey", agenda)
        self.assertEqual(markup({}, "")[1], "")

    def test_missing_player_skips_cues_without_losing_intro(self):
        boot, fixtures, _ = _early_sample()
        brief = build_brief(snapshot(), next_gw=10, now=NOW)
        brief["headlineDilemma"] = "Old question?"
        text, agenda = build_opening(brief, cards(), bootstrap=boot, fixtures=fixtures,
                                     hook={"gameweek":10}, live_feature={})
        self.assertIn("Where is the edge this week?",text)
        self.assertNotIn('id="intro-player"',render_brief(brief, cards=agenda))

    def test_agenda_focus_uses_the_spoken_window_and_only_real_logo_pairs(self):
        from vortex.day1_intro_feature import official_matchups, review_highlight
        boot, fixtures, hist = _early_sample()
        boot["events"][8].update(top_element=2,top_element_info={"id":2,"points":12})
        media = {1:{"badge":PNG,"name":"Example Town"}, 2:{"badge":PNG,"name":"Example City"}}
        review = review_highlight(boot,9,name_for=lambda p:p["name"],art_for=lambda _:PNG,teams=media)
        matches = official_matchups(
            [{"id":1,"event":10,"team_h":1,"team_a":2,"kickoff_time":"2026-11-07T16:00:00Z"},
             {"id":2,"event":10,"team_h":1,"team_a":9,"kickoff_time":"2026-11-07T16:00:00Z"}],10,media)
        self.assertEqual(len(matches),1)
        self.assertEqual(review["name"], "Example Forward")
        brief=build_brief(snapshot(),next_gw=10,now=NOW)
        brief["headlineDilemma"]="Old question?"
        text, agenda=build_opening(brief,cards(),bootstrap=boot,fixtures=fixtures,hook={"gameweek":10},
            live_feature={},agenda_motion={"reviewPlayer":review,"matchups":matches})
        cue=brief["agendaMotion"]["reviewCue"]
        self.assertIn(cue, text)
        self.assertIn("Example Forward", cue)
        seq={"This is":3,"Welcome":6,"Let's review":33,brief["headlineDilemma"]:1,
             cue:12,"fixtures":24}
        seq.update({c["anchor"]:9+i*6 for i,c in enumerate(agenda)})
        seq["Let's review"]=35
        def phrases(words,key,**kwargs):
            if key==cue:self.assertTrue(words and min(w["start"] for w in words)>=9)
            return seq[key],1.7
        t=build_timeline([{"start":t} for t in range(36)],duration=36,phrase_span=phrases,cards=agenda,
            hook_question=brief["headlineDilemma"],agenda_motion=brief["agendaMotion"])
        self.assertEqual(t["agendaReview"],[12,13.7])
        self.assertEqual(t["agendaFixtures"],[24,27])
        page=render_brief(brief,cards=agenda,timeline=t)
        self.assertIn('id="intro-review-player"',page)
        self.assertEqual(page.count('class="intro-matchup" hidden'),1)
        self.assertIn("VORTEX ANALYSIS",page)

if __name__ == '__main__':unittest.main()
