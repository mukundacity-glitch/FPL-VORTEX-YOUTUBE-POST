import unittest
from unittest.mock import patch
from video_studio.canonical_bindings import bind_model


class CanonicalBindingTests(unittest.TestCase):
    def setUp(self):
        self.receipt = dict(season='2026-27', start_gameweek=16, calculated_at='now',
                            engine_commit='a'*40, run_id='12', forecast_sha256='b'*64)
        self.view = dict(start_gameweek=16, forecast_recomputed=False,
                         forecast_sha256=self.receipt['forecast_sha256'])
        self.plan = dict(target_gameweek=16, scene_routes=[
            dict(section='intro', player_ids=[7, 8], ambiguous_players=[],
                 data_sources=['NEXT6_XPTS', 'xG'])])
        self.boot = dict(teams=[dict(short_name='ARS', code=3)],elements=[dict(id=7,first_name='Test',second_name='Player',selected_by_percent='12.3')])

    @patch('video_studio.canonical_bindings.build_next6_xpts')
    def test_exact_values_and_unresolved_sources(self, build):
        build.return_value = dict(rows=[dict(player_id=7, name='Player', total_xpts=31.23456,
            weeks=[dict(fixtures=[dict(opponent='ARS', xpts=5.12345, fdr=2.65)])])])
        result = bind_model(self.plan, self.boot, [], self.view, self.receipt)
        scene = result['scenes'][0]
        self.assertEqual(scene['player_cards'][0]['total_xpts'], 31.23456)
        self.assertEqual(scene['player_cards'][0]['full_name'],'Test Player')
        self.assertEqual(scene['player_cards'][0]['ownership_pct'],12.3)
        tile = scene['player_cards'][0]['weeks'][0]['fixtures'][0]
        self.assertEqual(tile['opponent_club_code'], 3)
        self.assertEqual(tile['xpts'], 5.12345)
        self.assertEqual(tile['fdr'], 2.65)
        self.assertEqual(scene['missing_player_ids'], [8])
        self.assertEqual(scene['unbound_sources'], ['xG'])
        self.assertEqual(result['provenance']['forecast_sha256'], 'b'*64)

    def test_wrong_target_or_recalculation_rejected(self):
        for view in [dict(self.view, start_gameweek=17),
                     dict(self.view, forecast_recomputed=True),
                     dict(self.view, forecast_sha256='c'*64)]:
            with self.assertRaises(ValueError):
                bind_model(self.plan, self.boot, [], view, self.receipt)
