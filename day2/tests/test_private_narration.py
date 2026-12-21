import asyncio
import hashlib
from types import SimpleNamespace

import pytest

from day2.avoid_evidence import avoid_narration
from day2.private_narration import combined_script, cue_plan, render_speech
from day2.private_preview import archived_fixture_difficulty


def test_verified_fixture_direction_and_strict_range():
    fixture={"team_h":17,"team_a":10,"team_h_difficulty":2,"team_a_difficulty":4}
    assert archived_fixture_difficulty(fixture,17)==2
    assert archived_fixture_difficulty(fixture,10)==4
    assert archived_fixture_difficulty({**fixture,"team_h_difficulty":True},17) is None
    assert archived_fixture_difficulty({**fixture,"team_h_difficulty":0},17) is None
    assert archived_fixture_difficulty({**fixture,"team_a_difficulty":"3"},10) is None
    with pytest.raises(ValueError,match="wrong club"):
        archived_fixture_difficulty(fixture,12)


def edition():
    m={"season":"2026–27","next_gameweek":17,"hub_revision":"a"*40}
    b={"kind":"day2_editorial_brief","season":m["season"],"gameweek":17,
       "hub_revision":m["hub_revision"],"draft_only":True,"can_publish":False,"forecast_ready":False,
       "sections":{k:[{"player_id":i,"name":f"Player {i}",
                       "draft_narration":[{"subheading":"Opening","spoken":"Price is £5.5m."}]}]
                   for i,k in enumerate(("buy","hold","sell","avoid"),1)}}
    return b,m


def test_all_four_cue_sections_order_and_exact_ryan_profile():
    b,m=edition()
    plan=cue_plan(b,m)
    assert [c["section"] for c in plan["cues"]]==["buy","hold","sell","avoid"]
    assert plan["speech_profile"]=={"voice":"en-GB-RyanNeural","rate":"+7%","pitch":"+0Hz","volume":"+0%",
                                    "lufs":-18.0,"dbtp":-1.5}
    first=plan["cues"][0]
    assert first["speech"]=="Price is five point five million pounds."
    assert first["text_sha256"]==hashlib.sha256(first["speech"].encode()).hexdigest()
    assert "## 4. AVOID" in combined_script(plan)
    assert not plan["can_publish"]
    b["sections"]["avoid"][0]["draft_narration"]=[]
    with pytest.raises(ValueError,match="Missing avoid"):
        cue_plan(b,m)


def test_avoid_not_confused_with_sell():
    e={"last_appearances":[{}]*3,"last_appearance_totals":{"total_points":9,"saves":8,"clean_sheets":1},
       "spoken_name":"Example Keeper","position":"GKP","price_m":4.5,"upcoming_by_gameweek":[{"matches":[]}],
       "squad_status":"a","availability_flag_pct":None}
    t=" ".join(beat["spoken"] for beat in avoid_narration(e))
    assert "not the same as telling owners to sell" in t
    assert "no fixture listed" in t and "8 saves" in t


def test_ryan_does_not_accept_missing_word_timing(tmp_path):
    class NoWords:
        def __init__(self,text,**kwargs):
            assert kwargs["voice"]=="en-GB-RyanNeural" and kwargs["boundary"]=="WordBoundary"
        async def stream(self):
            yield {"type":"audio","data":b"not actual audio"}
    fake=SimpleNamespace(__version__="7.3.1",Communicate=NoWords)
    with pytest.raises(ValueError,match="audio and word timings"):
        asyncio.run(render_speech(fake,"test",tmp_path/"a.mp3"))
