import unittest
from vortex.day1_personal_decisions import bind_personal_decisions

class TestPersonal(unittest.TestCase):
    def test_personal_lineup_is_bound_only_to_matching_edition(self):
        r=dict(season="2026-27",forecast_sha256="a"*64,run_id="1",engine_commit="b"*40,
               target_deadline="2026-12-12T13:30:00Z")
        prepared=dict(provenance=dict(r,start_gameweek=15))
        decision=dict(r,schema_version=1,scope="private_manager_no_chips_single_transfer",gameweek=15,
                      hold_lineups=[dict(gameweek=15,xi=list(range(1,12)),bench=[13,12,14,15],
                                         captain_id=5,vice_captain_id=4)],
                      transfer_options=[])
        actual=bind_personal_decisions(prepared,decision)
        self.assertEqual([p["player_id"] for p in actual["bench_order"]],[13,12,14,15])
        self.assertEqual(actual["captain_rankings"][0]["player_id"],5)
        with self.assertRaisesRegex(ValueError,"edition mismatch"):
            bind_personal_decisions(prepared,dict(decision,run_id="2"))
