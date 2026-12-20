import unittest
from video_studio.scene_routing import resolve_scene, route_episode


class SceneRoutingTests(unittest.TestCase):
    def setUp(self):
        self.fields = dict(team_stats='TEAM_STATS', xg='xG', defcon='DEFCON',
                           game_state='GAME_STATE', opponent_exploit='OPPONENT_EXPLOIT',
                           ownership='OWNERSHIP', next6_xpts='NEXT6_XPTS', chip_strategy='CHIP_STRATEGY')

    def test_wrong_box_matches_script(self):
        self.assertEqual(resolve_scene('intro', 'Game State Analysis: time spent winning')['data_sources'], ['GAME_STATE'])
        self.assertEqual(resolve_scene('defcon', 'Opponent Exploit Matrix', 'DEFCON')['data_sources'], ['OPPONENT_EXPLOIT'])

    def test_all_topics(self):
        for label, source in [('Team Statistics','TEAM_STATS'), ('Top xG Players','xG'),
                              ('DEFCON Monsters','DEFCON'), ('Game State Analysis','GAME_STATE'),
                              ('Opponent Exploit Matrix','OPPONENT_EXPLOIT'), ('Transfer Market','OWNERSHIP'),
                              ('Top xPts','NEXT6_XPTS'), ('Chip Strategy','CHIP_STRATEGY')]:
            self.assertEqual(resolve_scene('intro', label)['data_sources'], [source])

    def test_user_order_and_multi_sources(self):
        scripts = {'intro': 'Chip strategy and top xPts', 'final': 'Team statistics and chip strategy'}
        result = route_episode(scripts, self.fields)
        self.assertEqual([r['section'] for r in result['scene_routes']], list(scripts))
        self.assertEqual(result['report_order'], ['CHIP_STRATEGY','NEXT6_XPTS','TEAM_STATS'])
        self.assertEqual(result['report_script_sections']['CHIP_STRATEGY'], ['intro','final'])
        self.assertEqual(scripts['intro'], 'Chip strategy and top xPts')

    def test_review_moved(self):
        result = route_episode({'intro_brief':'My squad and my bench'}, self.fields)
        self.assertTrue(result['needs_manager_review'])
        self.assertFalse(route_episode({'review':'Game State Analysis'}, self.fields)['needs_manager_review'])

    def test_fallback_is_explicit(self):
        result = resolve_scene('game_state', 'Look at these numbers.', 'GAME_STATE')
        self.assertEqual(result['routing_basis'], 'box_fallback_no_topic_match')
        self.assertEqual(result['data_sources'], ['GAME_STATE'])
        self.assertEqual(resolve_scene('intro', 'Welcome back!')['data_sources'], [])

    def test_blank_and_generic_words(self):
        with self.assertRaises(ValueError): resolve_scene('intro', '  ')
        self.assertEqual(resolve_scene('intro', 'Great points for the team.')['data_sources'], [])

    def test_official_player_identity_and_ambiguity(self):
        roster = [dict(id=1, first_name='Nicolas', second_name='Jackson', web_name='Jackson'),
                  dict(id=2, first_name='Another', second_name='Jackson', web_name='Jackson'),
                  dict(id=3, first_name='Declan', second_name='Rice', web_name='Rice')]
        result = resolve_scene('intro', 'Nicolas Jackson and Rice have strong xPts.', roster=roster)
        self.assertEqual(result['player_ids'], [1, 3])
        self.assertEqual(result['data_sources'], ['NEXT6_XPTS'])
        self.assertEqual(result['player_card_style'], 'vortex_reference_hero_6gw')
        result = resolve_scene('intro', 'Jackson has xPts.', roster=roster)
        self.assertEqual(result['player_ids'], [])
        self.assertEqual(result['ambiguous_players'][0]['candidate_ids'], [1, 2])
        self.assertEqual(resolve_scene('intro', 'N.Jackson', roster=roster)['player_ids'], [1])
        self.assertEqual(resolve_scene('intro', 'I like rice.', roster=roster)['player_ids'], [])

    def test_explicit_graphics_cues_route_without_changing_narration(self):
        scripts = {'intro': 'Look at this.'}
        cues = {'intro': 'Show FDR, then the wildcard strategy.'}
        result = route_episode(scripts, self.fields, cues=cues)
        self.assertEqual(result['scene_routes'][0]['data_sources'], ['NEXT6_XPTS', 'CHIP_STRATEGY'])
        self.assertEqual(result['scene_routes'][0]['routing_basis'], 'cue_topic_match')
        self.assertEqual(scripts['intro'], 'Look at this.')

    def test_graphics_and_spoken_sources_are_combined_without_duplicates(self):
        route = resolve_scene('intro', 'Top xG players.', cue_text='Show xG and fixture difficulty')
        self.assertEqual(route['data_sources'], ['xG', 'NEXT6_XPTS'])
        self.assertEqual(route['routing_basis'], 'script_and_cue_topic_match')
