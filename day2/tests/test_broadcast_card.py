from pathlib import Path
import shutil

import pytest
from PIL import Image, ImageChops

from day2.broadcast_card import BroadcastCard, bar_domain, fixture_label, HEIGHT, WIDTH
from day2.private_preview import selected_players


def reserve_assets(root):
    font=Path(__file__).resolve().parents[1]/"assets"/"BarlowCondensed-SemiBold.ttf"
    for name in ("Bebas.ttf", "Barlow.ttf"):
        shutil.copyfile(font,root/name)
    for name in ("logo.png","crest.png","player.png"):
        Image.new("RGBA",(500,500),(50,125,180,230)).save(root/name)
    (root/"tokens.json").write_text('{"colors":{"white":"#fbfbfb","gold":"#dbb96f"},"fdr":{"2":["#00FF86","#000000"],"4":["#FF005A","#FFFFFF"]}}')


def test_native_animation_handles_double_blank_negative_and_missing(tmp_path):
    reserve_assets(tmp_path)
    fixtures = [{"opponent_short":"AAA","home":True,"fpl_fdr":2},{"opponent_short":"BBB","home":False,"fpl_fdr":4}]
    stats={k:None for k in ("total_points","appearances","starts","minutes","bonus","goals_scored",
                            "assists","expected_goals","expected_assists","clean_sheets","points_per_match")}
    model={"portrait":"player.png","crest":"crest.png","display_name":"A Long Synthetic Player Name",
           "club_name":"Synthetic with a long club name","position_name":"Midfielder","price_m":6.5,
           "ownership_pct":None,"category":"HOLD","season":"2026–27","settled_gameweek":15,
           "next_gameweek":17,"season_stats":stats,"settled_week":stats,"transfers":None,
           "recent_matches":[{"gameweek":14,"total_points":-2},{"gameweek":15,"total_points":0},
                             {"gameweek":15,"total_points":None}],
           "upcoming":[{"gameweek":17,"matches":fixtures},{"gameweek":18,"matches":[]}]}
    assert bar_domain([-2,0,None]) == (-2,1)
    assert fixture_label(fixtures)==["AAA (H)","BBB (A)"]
    renderer=BroadcastCard(tmp_path)
    start,end=renderer.draw(model,0),renderer.draw(model,2.4)
    assert start.size==end.size==(WIDTH,HEIGHT)==(3840,2160)
    assert end.getpixel((2080,1820))==(0,255,134)
    assert end.getpixel((2080,1880))==(255,0,90)
    assert ImageChops.difference(start,end).getbbox()
    assert ImageChops.difference(end,renderer.draw(model,3)).getbbox() is None


def test_all_editorial_categories_use_selection_from_pinned_brief():
    m={"season":"2026–27","next_gameweek":17,"hub_revision":"a"*40}
    brief={"kind":"day2_editorial_brief","season":m["season"],"gameweek":17,
           "hub_revision":m["hub_revision"],"draft_only":True,"can_publish":False,"forecast_ready":False,
           "sections":{k:[{"player_id":i}] for i,k in enumerate(("buy","hold","sell","avoid"),1)}}
    assert selected_players(brief,m)==[(1,"BUY"),(2,"HOLD"),(3,"SELL"),(4,"AVOID")]
    for changes in ({"hub_revision":"other"},{"gameweek":18},{"can_publish":True},{"forecast_ready":True}):
        with pytest.raises(ValueError,match="does not match"):
            selected_players({**brief,**changes},m)
