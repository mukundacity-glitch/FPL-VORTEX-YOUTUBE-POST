import datetime as dt
import unittest

from video_studio import fixture_status as fs

NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)  # Sunday


def team(i, code, name, short):
    return dict(id=i, code=code, name=name, short_name=short)


TEAMS = {t['id']: t for t in (
    team(1, 3, 'Arsenal', 'ARS'), team(2, 1, 'Man Utd', 'MUN'), team(3, 8, 'Chelsea', 'CHE'),
    team(4, 7, 'Aston Villa', 'AVL'), team(5, 36, 'Brighton', 'BHA'), team(6, 40, 'Ipswich Town', 'IPS'),
    team(7, 11, 'Fulham', 'FUL'), team(8, 12, 'Leeds', 'LEE'))}


def fixture(fid, home, away, kickoff, *, finished=False, started=False):
    return dict(id=fid, event=16, team_h=home, team_a=away, kickoff_time=kickoff,
                finished=False, finished_provisional=finished, started=started or finished)


class StateTests(unittest.TestCase):
    def test_fixture_states(self):
        self.assertEqual(fs.fixture_state(dict(finished=True)), fs.FINISHED)
        self.assertEqual(fs.fixture_state(dict(finished_provisional=True)), fs.FINISHED)
        self.assertEqual(fs.fixture_state(dict(started=True, kickoff_time='x')), fs.LIVE)
        self.assertEqual(fs.fixture_state(dict(kickoff_time='2026-12-21T20:00:00Z')), fs.UPCOMING)
        self.assertEqual(fs.fixture_state(dict(kickoff_time=None)), fs.UNSCHEDULED)

    def test_player_states_including_double_gameweek(self):
        F, L, U = fs.FINISHED, fs.LIVE, fs.UPCOMING
        self.assertEqual(fs.player_state([]), 'no_fixture')
        self.assertEqual(fs.player_state([F]), 'played')
        self.assertEqual(fs.player_state([U]), 'pending')
        self.assertEqual(fs.player_state([F, U]), 'partial')
        self.assertEqual(fs.player_state([F, L]), 'live')


class WordingTests(unittest.TestCase):
    def phrase(self, kickoff, now=NOW):
        return fs.when_phrase(fs.parse_kickoff(kickoff), now)

    def test_today_tomorrow_weekday_and_date(self):
        self.assertEqual(self.phrase('2026-12-20T16:30:00Z'), 'later today at 4:30 pm')
        self.assertEqual(self.phrase('2026-12-21T20:00:00Z'), 'tomorrow, Monday')
        self.assertEqual(self.phrase('2026-12-23T19:45:00Z'), 'on Wednesday')
        self.assertEqual(self.phrase('2026-12-31T15:00:00Z'), 'on 31 December')
        self.assertEqual(fs.when_phrase(None, NOW), 'on a date still to be confirmed')

    def test_uk_clock_applies_summer_time(self):
        now = dt.datetime(2026, 7, 20, 12, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(self.phrase('2026-07-20T15:00:00Z', now), 'later today at 4:00 pm')
        # 23:30 UTC is already after midnight in the UK during summer.
        self.assertEqual(self.phrase('2026-07-20T23:30:00Z', now), 'tomorrow, Tuesday')

    def test_notice_for_remaining_games_uses_full_club_names(self):
        rows = fs.fixture_report([
            fixture(1, 7, 8, '2026-12-19T15:00:00Z', finished=True),
            fixture(2, 1, 2, '2026-12-20T16:30:00Z'),
            fixture(3, 3, 4, '2026-12-21T20:00:00Z')], TEAMS, NOW)
        self.assertEqual(fs.status_notice(rows, NOW),
            'There are still two fixtures to play this gameweek. Arsenal face Manchester United later today '
            'at 4:30 pm, and Chelsea face Aston Villa tomorrow, Monday.')
        self.assertFalse(rows['complete'])
        self.assertEqual((rows['finished'], rows['to_play'], rows['total']), (1, 2, 3))

    def test_notice_for_live_and_single_remaining_game(self):
        rows = fs.fixture_report([
            fixture(1, 5, 6, '2026-12-20T14:00:00Z', started=True),
            fixture(2, 3, 4, '2026-12-21T20:00:00Z')], TEAMS, NOW)
        self.assertEqual(fs.status_notice(rows, NOW),
            'Brighton and Hove Albion against Ipswich Town is still in play. '
            'There is still one fixture to play this gameweek. Chelsea face Aston Villa tomorrow, Monday.')

    def test_no_notice_when_everything_is_finished(self):
        rows = fs.fixture_report([fixture(1, 7, 8, '2026-12-19T15:00:00Z', finished=True)], TEAMS, NOW)
        self.assertTrue(rows['complete'])
        self.assertEqual(fs.status_notice(rows, NOW), '')


class ScriptTests(unittest.TestCase):
    roster = [dict(id=1, web_name='Raya', first_name='David', second_name='Raya'),
              dict(id=2, web_name='Hill', first_name='James', second_name='Hill')]

    def test_notice_follows_first_line_naming_a_pending_player(self):
        script = 'Opening line.\nHill scored well.\nRaya has yet to play.\nClosing line.'
        out = fs.insert_notice(script, 'NOTICE.', {1}, self.roster)
        self.assertEqual(out.split('\n'), ['Opening line.', 'Hill scored well.', 'Raya has yet to play.', 'NOTICE.', 'Closing line.'])

    def test_notice_is_appended_when_no_pending_player_is_named(self):
        out = fs.insert_notice('Hill scored well.', 'NOTICE.', {1}, self.roster)
        self.assertEqual(out, 'Hill scored well.\nNOTICE.')

    def test_empty_notice_leaves_the_script_untouched(self):
        self.assertEqual(fs.insert_notice('Exact words.', '', {1}, self.roster), 'Exact words.')


class SquadTests(unittest.TestCase):
    def squad(self):
        return [dict(player_id=1, slot=1, multiplier=2), dict(player_id=2, slot=2, multiplier=1),
                dict(player_id=3, slot=12, multiplier=0)]

    elements = [dict(id=1, team=1), dict(id=2, team=2), dict(id=3, team=1)]
    fixtures = [fixture(1, 1, 2, '2026-12-20T16:30:00Z'), fixture(2, 7, 8, '2026-12-19T15:00:00Z', finished=True)]

    def test_unplayed_players_keep_no_points_even_if_live_feed_says_zero(self):
        squad = self.squad()
        live = [dict(id=1, stats=dict(total_points=0, minutes=0))]
        fs.annotate_squad(squad, self.elements, self.fixtures, live, [])
        self.assertEqual([p['status'] for p in squad], ['pending', 'pending', 'pending'])
        self.assertTrue(all(p['gw_points'] is None for p in squad))

    def test_played_players_show_observed_points(self):
        squad = [dict(player_id=1, slot=1, multiplier=2)]
        elements = [dict(id=1, team=7)]
        live = [dict(id=1, stats=dict(total_points=6, minutes=90))]
        fs.annotate_squad(squad, elements, self.fixtures, live, [])
        self.assertEqual((squad[0]['status'], squad[0]['gw_points'], squad[0]['active_multiplier']), ('played', 6, 2))

    def test_automatic_substitution_moves_the_multiplier(self):
        squad = self.squad()
        mult = fs.active_multipliers(squad, [dict(element_out=2, element_in=3)])
        self.assertEqual(mult, {1: 2, 2: 0, 3: 1})

    def test_reconcile_accepts_gross_or_net_and_flags_a_mismatch(self):
        squad = [dict(gw_points=5, active_multiplier=2), dict(gw_points=3, active_multiplier=1),
                 dict(gw_points=None, active_multiplier=1)]
        self.assertTrue(fs.reconcile(squad, 13, 0)['matches'])
        self.assertTrue(fs.reconcile(squad, 9, 4)['matches'])
        check = fs.reconcile(squad, 53, 0)
        self.assertFalse(check['matches'])
        self.assertEqual(check['active_players_still_to_score'], 1)


if __name__ == '__main__':
    unittest.main()
