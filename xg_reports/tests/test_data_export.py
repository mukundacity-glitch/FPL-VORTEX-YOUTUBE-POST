"""Exact data capture leaves the original renderer and selection results untouched."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

from xg_reports.data_export import install


class ExportTests(unittest.TestCase):
    def test_capture_original_values_without_recalculating(self):
        import pandas as pd
        with TemporaryDirectory() as temp:
            root = Path(temp)
            out = root/'GAME_STATE'/'1.png'
            out.parent.mkdir()
            (root/'OPPONENT_EXPLOIT').mkdir()
            result = SimpleNamespace(extra={'rows': [{'name': 'Original', 'x': .8, 'y': 72.}]})
            n = SimpleNamespace(draw_game_state_chart=Mock(return_value='same chart'),
                _portrait=Mock(return_value=('image', 'draw')), _txt=Mock(return_value='same text'),
                _new_output=Mock(return_value='same paths'), resolve_out_dir=lambda _: root,
                build_vulnerability=Mock(return_value=result))
            original_select = n.build_vulnerability
            install(n)
            df = pd.DataFrame([{'team': 'Example', 'winning': 31.25, 'drawing': 50., 'losing': 18.75}])
            self.assertEqual(n.draw_game_state_chart(df, 'Title', 'Subtitle', 'Footer', out), 'same chart')
            self.assertEqual(json.loads((out.parent/'1.data.json').read_text())['game_state'][0]['winning'], 31.25)
            snap = SimpleNamespace(gameweek=lambda: 18, teams={1: {'id': 1, 'short_name': 'EXA'}})
            history = ({(1, 'H'): 5}, {(1, 'H', 2): 1.25}, {}, {}, ['original source'], .98)
            self.assertIs(n.build_vulnerability(None, snap, None, None, history=history), result)
            self.assertEqual(original_select.call_count, 1)
            self.assertEqual(n._portrait('OPPONENT EXPLOIT MATRIX'), ('image', 'draw'))
            self.assertEqual(n._txt('draw', '1.25', 431, 280, 100), 'same text')
            self.assertEqual(n._new_output('OPPONENT_EXPLOIT', None, '', {}, {}, 20), 'same paths')
            data = json.loads((root/'OPPONENT_EXPLOIT'/'1.data.json').read_text())
            self.assertEqual(data['displayed_cells'], [{'x': 431, 'y': 280, 'value': '1.25'}])
            self.assertEqual(data['conceded_npxg'][0]['npxg'], 1.25)
            self.assertEqual(data['player_targets'], result.extra['rows'])
