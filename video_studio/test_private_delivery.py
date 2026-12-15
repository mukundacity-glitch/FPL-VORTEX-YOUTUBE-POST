import unittest
from datetime import datetime, timezone
from unittest.mock import patch, Mock

from video_studio.episode_boards import TITLES, REPORTS, FIELDS
from video_studio.release_contract import review_identity,release_blockers,REVIEW_FLAGS
from video_studio.private_delivery import upload


class PrivateDeliveryTests(unittest.TestCase):
    def setUp(self):
        order=list(TITLES)
        self.episode={'script_order':order,'target_gameweek':16,'render_profile':{'name':'final'}}
        reports={source:{'rows':[{field:1 for field,_,_ in fields}]} for source,fields in FIELDS.items()}
        reports['MANAGER_REVIEW']={};reports['CHIP_STRATEGY']={'wildcard':{'status':'ready'},'free_hit':{'status':'ready'}}
        next6=dict(reports.pop('NEXT6_XPTS'),complete_horizon=True)
        self.bindings={'reports':reports,'next6_xpts':next6,'blocked_reports':{},
            'provenance':{'forecast_sha256':'a'*64,'season':'2026-27'},
            'official_assets':{'players':{},'crests':{},'generated_assets':False},
            'scenes':[{'section':s,'sources':[],'player_cards':[],'missing_player_ids':[],
                       'ambiguous_players':[]} for s in order]}
        self.approval={'identity':review_identity(self.episode,self.bindings),
                       'checks':{key:True for key in REVIEW_FLAGS}}
        self.receipt={'identity':self.approval['identity']}
        self.journal={}
        self.api=Mock()
        self.channel=Mock(return_value={'id':'channel'})
        self.find=Mock(return_value=None)
        self.insert=Mock(return_value='abcdefghijk')
        self.confirm=Mock()
        self.persist=Mock()
        self.season=Mock(return_value=('2026-2027',datetime(2026,7,1,tzinfo=timezone.utc)))

    def test_no_approval_no_final(self):
        self.assertIn('Exact episode, source and asset review not recorded',
                      release_blockers(self.episode,self.bindings,None))
        self.assertEqual(release_blockers(self.episode,self.bindings,self.approval),[])
        self.bindings['reports'].pop('GAME_STATE')
        self.assertIn('Required verified scene evidence is missing',release_blockers(self.episode,self.bindings,self.approval))

    def deliver(self):
        return upload('video.mp4',self.receipt,self.episode,self.bindings,self.approval,self.journal,
            service=self.api,verify_channel=self.channel,find=self.find,insert=self.insert,
            confirm=self.confirm,persist=self.persist,season_lookup=self.season)

    @patch('video_studio.private_delivery.checked_final',return_value='b'*64)
    def test_durable_journal_and_deduplication(self,check):
        self.assertEqual(self.deliver(),'abcdefghijk')
        self.assertEqual(self.insert.call_count,1)
        self.assertEqual(self.persist.call_count,2)
        self.assertEqual(self.deliver(),'abcdefghijk')
        self.assertEqual(self.insert.call_count,1)
        self.assertEqual(self.confirm.call_count,2)

    @patch('video_studio.private_delivery.checked_final',return_value='b'*64)
    def test_ambiguous_insert_is_not_repeated(self,check):
        self.insert.side_effect=RuntimeError('lost response')
        with self.assertRaises(RuntimeError):self.deliver()
        with self.assertRaisesRegex(RuntimeError,'Prior upload outcome unresolved'):self.deliver()
        self.assertEqual(self.insert.call_count,1)

    @patch('video_studio.private_delivery.checked_final',side_effect=ValueError('bad media'))
    def test_invalid_final_never_calls_youtube(self,check):
        with self.assertRaises(ValueError):self.deliver()
        self.api.assert_not_called()
