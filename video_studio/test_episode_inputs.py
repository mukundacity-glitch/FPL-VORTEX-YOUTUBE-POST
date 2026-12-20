import datetime as dt
import json
import unittest
from video_studio.episode_inputs import build_episode, script_text, manager_secret, configured_manager_id, DEFAULT_MANAGER_ID, SECTIONS, REPORT_SCRIPT_FIELDS, SCRIPT_ORDER, NoSectionsError


class InputTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 14, tzinfo=dt.timezone.utc)
        self.secret = '987654321'
        self.picks = [dict(element=i, position=i, multiplier=2 if i==1 else int(i<=11), is_captain=i==1, is_vice_captain=i==2) for i in range(1,16)]
        self.payloads = {'bootstrap-static/': {'events':[dict(id=15,deadline_time='2026-12-12T12:00:00Z',data_checked=False),dict(id=16,deadline_time='2026-12-19T12:00:00Z')], 'elements':[dict(id=i,web_name=f'Player {i}',team=1+(i-1)//5) for i in range(1,16)],
            'teams':[dict(id=n,code=100+n,name=nm,short_name=sh) for n,nm,sh in ((1,'Arsenal','ARS'),(2,'Chelsea','CHE'),(3,'Leeds','LEE'),(4,'Fulham','FUL'))]},
            f'entry/{self.secret}/history/': {'current':[dict(event=14,overall_rank=2000),dict(event=15,points=55,total_points=900,overall_rank=1700,points_on_bench=7,event_transfers_cost=4)], 'entry':self.secret},
            f'entry/{self.secret}/event/15/picks/': {'picks':self.picks,'entry':self.secret,'manager_name':'PRIVATE'},
            # Arsenal v Chelsea finished; Leeds v Fulham is tomorrow (UK) and not started.
            'fixtures/?event=15': [dict(id=1,event=15,team_h=1,team_a=2,finished=False,finished_provisional=True,started=True,kickoff_time='2026-12-13T15:00:00Z'),
                                   dict(id=2,event=15,team_h=3,team_a=4,finished=False,finished_provisional=False,started=False,kickoff_time='2026-12-15T20:00:00Z')],
            'event/15/live/': {'elements':[dict(id=i,stats=dict(total_points=5 if i<=10 else 0,minutes=90 if i<=10 else 0)) for i in range(1,16)]}}

    def build(self, intro='Welcome back!', **kwargs):
        return build_episode(self.secret,intro,get=self.payloads.__getitem__,now=self.now,**kwargs)

    def test_review_and_no_identity(self):
        p=self.build(review='My bench decision was poor.',final='Good luck!')
        self.assertEqual(p['target_gameweek'],16)
        self.assertEqual(p['review']['rank_movement'],300)
        self.assertTrue(p['review']['provisional'])
        self.assertEqual(len(p['review']['squad']),15)
        self.assertNotIn(self.secret,json.dumps(p))
        self.assertNotIn('PRIVATE',json.dumps(p))
        self.assertEqual(p['report_order'], [])
    def test_dynamic_script(self):
        self.assertEqual(self.build('A new intro')['scripts']['intro'],'A new intro')
    def test_all_blank_fails_before_fetch(self):
        with self.assertRaises(NoSectionsError):
            build_episode(self.secret, ' ', get=lambda _: self.fail('Unexpected API call'), now=self.now)

    def test_intro_optional(self):
        plan = self.build(' ', intro_brief='Why this matters')
        self.assertEqual(plan['script_order'], ['intro_brief'])
        self.assertIsNone(plan['review'])
    def test_identity_rejection(self):
        for value in (self.secret,'987 654 321','https://fantasy.premierleague.com/entry/999/'):
            with self.assertRaises(ValueError): self.build(value)
    def test_invalid_secret(self):
        for value in ('','abc','0','1/2'):
            with self.assertRaises(ValueError): manager_secret(value)
    def test_bad_squad(self):
        self.picks.pop()
        with self.assertRaises(ValueError): self.build(review="Review")
    def test_exact_user_wording(self):
        self.assertEqual(script_text('I am not selling him.\nReally!',self.secret),'I am not selling him.\nReally!')

    def test_default_manager_without_secret(self):
        self.assertEqual(configured_manager_id({}), DEFAULT_MANAGER_ID)
        self.assertEqual(configured_manager_id({'STUDIO_FPL_MANAGER_ID':'  '}), DEFAULT_MANAGER_ID)
        self.assertEqual(configured_manager_id({'STUDIO_FPL_MANAGER_ID':self.secret}), self.secret)
        with self.assertRaises(ValueError): configured_manager_id({'STUDIO_FPL_MANAGER_ID':'bad'})

    def test_default_manager_identity_not_in_manifest(self):
        payloads = {k.replace(self.secret, DEFAULT_MANAGER_ID):v for k,v in self.payloads.items()}
        plan = build_episode(configured_manager_id({}), 'Welcome back!', get=payloads.__getitem__, now=self.now)
        self.assertNotIn(DEFAULT_MANAGER_ID, json.dumps(plan))
        with self.assertRaises(ValueError):
            build_episode(DEFAULT_MANAGER_ID, 'My entry is '+DEFAULT_MANAGER_ID, get=payloads.__getitem__, now=self.now)

    def test_all_twelve_script_fields(self):
        values = {key: 'My commentary on ' + key for key in REPORT_SCRIPT_FIELDS}
        plan = self.build('Intro', review='Review', final='Final', intro_brief='Brief', report_scripts=values)
        self.assertEqual(list(plan['scripts']), list(SCRIPT_ORDER))
        self.assertEqual(len(plan['scripts']), 12)
        self.assertEqual(plan['report_scripts'], dict(zip(SECTIONS, values.values())))
        self.assertEqual(plan['commentary_mode'], 'manual')

    def test_blank_reports_preserved(self):
        plan = self.build(report_scripts={'xg': 'Keep this wording.'})
        self.assertEqual(plan['report_scripts']['xG'], 'Keep this wording.')
        self.assertNotIn('DEFCON', plan['report_scripts'])
        self.assertEqual(plan['report_order'], ['xG'])
        self.assertEqual(plan['script_order'], ['intro', 'xg'])

    def test_reject_identity_on_any_report(self):
        for key in REPORT_SCRIPT_FIELDS:
            with self.assertRaises(ValueError):
                self.build(report_scripts={key: self.secret})

    def test_unknown_report_rejected(self):
        with self.assertRaises(ValueError):
            self.build(report_scripts={'unknown': 'Text'})

    def test_review_skipped_without_manager_requests(self):
        def bootstrap_only(path):
            self.assertEqual(path, 'bootstrap-static/')
            return self.payloads[path]
        plan = build_episode(self.secret, '', review=' \t\n', final='Good luck',
                             report_scripts={'team_stats': ' ', 'chip_strategy': 'Chips'},
                             get=bootstrap_only, now=self.now)
        self.assertIsNone(plan['review'])
        self.assertEqual(plan['script_order'], ['chip_strategy', 'final'])
        self.assertEqual(plan['report_order'], ['CHIP_STRATEGY'])
        self.assertEqual(plan['scripts'], {'chip_strategy': 'Chips', 'final': 'Good luck'})

    def test_intro_brief_identity_rejected(self):
        with self.assertRaises(ValueError): self.build(intro_brief=self.secret)

    def test_misplaced_report_keeps_original_sequence(self):
        plan = self.build('Game State Analysis: time spent winning.',
                          review='Opponent Exploit Matrix', final='Good luck!',
                          report_scripts={'game_state':'Top xPts for the next six gameweeks'})
        self.assertEqual(plan['script_order'], ['intro', 'review', 'game_state', 'final'])
        self.assertEqual(plan['report_order'], ['GAME_STATE', 'OPPONENT_EXPLOIT', 'NEXT6_XPTS'])
        self.assertEqual(plan['report_scripts']['GAME_STATE'], plan['scripts']['intro'])
        self.assertIsNone(plan['review'])
        self.assertEqual(plan['scene_routes'][0]['data_sources'], ['GAME_STATE'])

    def test_partial_gameweek_marks_pending_players_without_changing_script(self):
        script='Player 1 delivered.\nPlayer 11 is still to play.\nBack to the rest.'
        p=self.build(review=script,final='Good luck!')
        review=p['review']
        status={x['player_id']:x for x in review['squad']}
        self.assertEqual((status[1]['status'],status[1]['gw_points']),('played',5))
        # The live feed lists zero for unplayed players; the review must not show it.
        self.assertEqual((status[11]['status'],status[11]['gw_points']),('pending',None))
        self.assertFalse(review['fixtures_complete'])
        self.assertEqual((review['fixture_status']['finished'],review['fixture_status']['to_play']),(1,1))
        self.assertTrue(review['points_check']['matches'])
        notice='There is still one fixture to play this gameweek. Leeds face Fulham tomorrow, Tuesday.'
        self.assertEqual(review['status_notice'],notice)
        self.assertIsNone(p["auto_narration"])
        self.assertEqual(p["sections"]["review"]["script"], script)
        self.assertEqual(p["scripts"]["review"], script)

    def test_misplaced_manager_review(self):
        plan = self.build('My squad and my bench.', review='')
        self.assertEqual(plan['review']['points'], 55)
        self.assertEqual(plan['script_order'], ['intro'])
        self.assertEqual(plan['scene_routes'][0]['data_sources'], ['MANAGER_REVIEW'])

    def test_graphics_cues_reach_the_episode_routes_without_being_spoken(self):
        intro = '[SCRIPT]\nLook at this.\n[GRAPHICS]\nShow FDR and wildcard strategy.'
        plan = self.build(intro)
        self.assertEqual(plan['scripts']['intro'], 'Look at this.')
        self.assertEqual(plan['sections']['intro']['script'], 'Look at this.')
        self.assertEqual(plan['scene_routes'][0]['data_sources'], ['NEXT6_XPTS', 'CHIP_STRATEGY'])
        self.assertEqual(plan['scene_routes'][0]['routing_basis'], 'cue_topic_match')

    def test_locked_episode_keeps_chapter_source_and_explicit_graphics_cues(self):
        values = {k: 'Narration.' for k in REPORT_SCRIPT_FIELDS}
        values['team_stats'] = '[SCRIPT]\nKeep these words.\n[GRAPHICS]\nShow FDR.'
        values['game_state'] = 'This mentions xG, but is still game state.'
        plan = self.build('Intro', intro_brief='Brief', review='Review', final='Final', report_scripts=values)
        routes = {r['section']: r for r in plan['scene_routes']}
        self.assertEqual(plan['scripts']['team_stats'], 'Keep these words.')
        self.assertEqual(routes['team_stats']['data_sources'], ['TEAM_STATS', 'NEXT6_XPTS'])
        self.assertEqual(routes['game_state']['data_sources'], ['GAME_STATE'])
        self.assertEqual(routes['team_stats']['routing_basis'], 'locked_full_episode_with_cues')

    def test_visual_manager_reference_is_private_and_not_spoken(self):
        from video_studio.episode_inputs import prepare_validated_sections
        review = f'[SCRIPT]\nExact review words.\n[ANIMATION]\nSoccer pitch for Manager ID {self.secret} with a rank ladder.\n[GRAPHICS]\nShow FDR.'
        preflight = prepare_validated_sections({'review': review}, self.secret, 'draft')
        plan = self.build("Intro.", intro_brief="Brief.", review=review, final="Final.", report_scripts={k: "Narration." for k in REPORT_SCRIPT_FIELDS})
        self.assertEqual(plan['scripts']['review'], 'Exact review words.')
        self.assertEqual(plan['sections']['review'], preflight['sections']['review'])
        self.assertIn('configured manager', plan['sections']['review']['directions']['animation'])
        self.assertNotIn(self.secret, json.dumps(preflight))
        self.assertNotIn(self.secret, json.dumps(plan))
        route = next(r for r in plan['scene_routes'] if r['section'] == 'review')
        self.assertIn('MANAGER_REVIEW', route['data_sources'])

    def test_visual_mismatch_and_spoken_identity_fail_before_fetch(self):
        values = (
            '[SCRIPT]\nWords.\n[ANIMATION]\nManager ID 987654322',
            f'[SCRIPT]\nManager ID {self.secret}\n[ANIMATION]\nPitch.',
            f'[SCRIPT]\nWords.\n[TIMING]\n{self.secret}',
            '[SCRIPT]\nWords.\n[GRAPHICS]\nhttps://fantasy.premierleague.com/entry/999/',
        )
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_episode(self.secret, review=value, get=lambda _: self.fail('Unexpected API call'), now=self.now)
