from video_studio.scene_routing import route_episode
R = [{'id':1,'first_name':'Dominic','second_name':'Calvert-Lewin','web_name':'Calvert-Lewin'},
     {'id':2,'first_name':'Gabriel','second_name':'Magalhaes','web_name':'Gabriel'},
     {'id':3,'first_name':'Erling','second_name':'Haaland','web_name':'Haaland'},
     {'id':4,'first_name':'Gabriel','second_name':'Jesus','web_name':'Gabriel'}]
F = {'chip_strategy':'CHIP_STRATEGY'}
def route(scripts, cues, roster=R):
    return {r['section']:r for r in route_episode(scripts, F, roster, cues)['scene_routes']}
def test_intro_animation_adds_hero():
    r = route({'intro':'Welcome back.'}, {'intro':'Introduce Calvert-Lewin on screen'})['intro']
    assert r['player_ids'] == [1]
def test_intro_keeps_narration_and_dedupes():
    r = route({'final':'Haaland is the pick.'}, {'final':'Haaland card. Calvert-Lewin'})['final']
    assert r['player_ids'] == [3, 1]
def test_chapter_cue_only_when_hero_card_asked():
    r = route({'chip_strategy':'Chips.'}, {'chip_strategy':'Show Haaland chart\\nshow premium Haaland hero card'})['chip_strategy']
    assert r['cue_player_ids'] == [3] and r['player_ids'] == []
def test_ambiguous_skipped():
    r = route({'chip_strategy':'Chips.'}, {'chip_strategy':'Gabriel hero card'})['chip_strategy']
    assert r['cue_player_ids'] == [] and r['skipped_cue_players'] and r['ambiguous_players'] == []
def test_no_cues_unchanged():
    r = route({'intro':'Haaland.'}, None)['intro']
    assert r['player_ids'] == [3] and r['cue_player_ids'] == []
