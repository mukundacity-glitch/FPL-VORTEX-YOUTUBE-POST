import unittest

from day2.analysis_cards import (comparison_player, differential, exposure_script,
                                 horizon_values, replace_block)
from day2.model_risk import differential_ranking, exposure_scores


class AnalysisCards(unittest.TestCase):
    def test_zero_exposure_is_not_replaced_by_overall_ownership(self):
        row = dict(full_name="Test Player", relevant_eo=0.0, relevant_eo_label="TOP 1K EO",
                   overall_ownership=7.0, expected_minutes=79, xpts_3gw=12.2,
                   purpose="FORM", verdict="CONSIDER")
        line = differential(row, 1)
        self.assertIn("0.0 percent effective ownership", line)
        self.assertIn("79 minutes", line)
        self.assertIn("12.2 points", line)
        self.assertLess(len(line.split()), 45)
        row.update(relevant_eo=None)
        self.assertIn("7.0 percent overall ownership", differential(row, 2))

    def test_horizon_includes_double_and_blank_without_moving_end_date(self):
        fixtures = [{"gw": gw} for gw in [10, 10, 13, 14]]
        self.assertEqual(horizon_values(fixtures, [1, 2, 3, 4], [10, 11, 12]), [1, 2])
        with self.assertRaises(ValueError):
            horizon_values(fixtures, [1], [10])

    def test_measured_cues_and_no_fabricated_approval(self):
        rows = [dict(id=i, full_name=f"Player {i}", trap_score=65-i, exposure=10,
                     xpts_5gw=12.5, expected_minutes_raw=68, action="monitor")
                for i in range(7)]
        comparison = comparison_player(rows, rows[:5])
        self.assertEqual(comparison["id"], 6)
        line = exposure_script(rows[:3], comparison, lambda r: "minutes",
                               lambda r: r["action"], 5)
        for phrase in ("The clearest warning is Player 0", "Player 1 presents a different trap",
                       "Then Player 2", "The contrast is Player 6",
                       "Treat this as a warning system, not an automatic sell list"):
            self.assertEqual(line.count(phrase), 1)
        self.assertNotIn("approves", line)
        self.assertLess(len(line.split()), 140)
        rows[-1].update(action="MODEL APPROVES", trap_score=20.1)
        self.assertEqual(comparison_player(rows, rows[:5])["action"], "MONITOR BEFORE BUY")
        rows[-1].update(trap_score=19.9, expected_minutes_raw=59.)
        self.assertEqual(comparison_player(rows, rows[:5])["action"], "MONITOR BEFORE BUY")
        rows[-1].update(expected_minutes_raw=60.)
        self.assertEqual(comparison_player(rows, rows[:5])["action"], "MODEL APPROVES")
        with self.assertRaises(ValueError):
            comparison_player(rows, rows)

    def test_upstream_rank_and_exposure_scores(self):
        base = dict(id=1, xpts_5gw=18., differential_leverage=10., minutes_security_score=70.,
                    fixture_score=60., underlying_score=50., role_score_raw=80., overall_ownership=4.)
        self.assertEqual(differential_ranking([base])[0]['vds'], 58.5)
        risk = dict(id=1, eo_excess_raw=0., projection_gap_raw=0., projection_disagreement_raw=0.,
                    start_probability=100., p60_probability=100., expected_minutes_raw=90.,
                    fixture_score=80., role_support_score=90.)
        self.assertEqual(exposure_scores([risk])[0]['trap_score'], 4.)
        with self.assertRaises(ValueError):
            exposure_scores([risk, risk])
        with self.assertRaises(ValueError):
            differential_ranking([dict(base, xpts_5gw=float("nan"))])

    def test_pinned_source_change_fails_closed(self):
        with self.assertRaises(ValueError):
            replace_block("start start end", "start", "end", "new")
