import unittest
import hashlib
from datetime import datetime, timezone
from unittest.mock import patch, Mock

from video_studio.episode_boards import TITLES, REPORTS, FIELDS
from video_studio.release_contract import review_identity,release_blockers,REVIEW_FLAGS
from video_studio.private_delivery import upload, checked_draft, delivery_package, checked_narration_receipt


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
        self.receipt={'identity':self.approval['identity'],'renderer_revision':'a'*64}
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

    def deliver_draft(self):
        return upload('video.mp4',self.receipt,self.episode,self.bindings,None,self.journal,
            service=self.api,verify_channel=self.channel,find=self.find,insert=self.insert,
            confirm=self.confirm,persist=self.persist,season_lookup=self.season,draft_review=True)

    @patch('video_studio.private_delivery.checked_draft',return_value='b'*64)
    @patch('video_studio.private_delivery.checked_final',side_effect=AssertionError('unexpected final path'))
    def test_private_draft_label_and_deduplication(self,final_check,draft_check):
        self.episode['render_profile']['name']='draft'
        self.receipt['identity']=review_identity(self.episode,self.bindings)
        self.assertEqual(self.deliver_draft(),'abcdefghijk')
        package=self.insert.call_args.args[1]
        self.assertIn('DRAFT REVIEW',package['metadata']['title'])
        self.assertIn('Not approved for publication',package['metadata']['description'])
        self.assertTrue(any('manual-studio-draft-review' in t for t in package['upload_tags']))
        self.assertEqual(self.deliver_draft(),'abcdefghijk')
        self.assertEqual(self.insert.call_count,1)
        self.assertEqual(self.confirm.call_count,2)

    @patch('video_studio.private_delivery.checked_draft',return_value='b'*64)
    def test_corrected_renderer_does_not_reuse_old_draft(self,check):
        self.episode['render_profile']['name']='draft'
        self.receipt['identity']=review_identity(self.episode,self.bindings)
        self.deliver_draft()
        self.receipt['renderer_revision']='c'*64
        self.insert.return_value='bcdefghijkl'
        self.assertEqual(self.deliver_draft(),'bcdefghijkl')
        self.assertEqual(self.insert.call_count,2)
        self.assertEqual(len(self.journal),2)
        self.deliver_draft()
        self.assertEqual(self.insert.call_count,2)

    @patch('video_studio.private_delivery.renderer_revision',return_value='a'*64)
    def test_narration_receipt_cannot_reuse_changed_script_or_renderer(self,revision):
        episode={'script_order':['intro'],'sections':{'intro':{'script':'Exact original words.'}}}
        scene={'section':'intro','source_narration_sha256':hashlib.sha256(b'Exact original words.').hexdigest(),
               'tts_input_sha256':'b'*64,'tts_boundaries_sha256':'c'*64,'audio_sha256':'d'*64,
               'boundary_audit':{'ordered_boundaries':True,'exact_normalized_text_match':True}}
        receipt={'renderer_revision':'a'*64,'scenes':[scene]}
        checked_narration_receipt(receipt,episode,final=True)
        scene['boundary_audit']['exact_normalized_text_match']=False
        checked_narration_receipt(receipt,episode)
        with self.assertRaisesRegex(ValueError,'word-boundary evidence'):
            checked_narration_receipt(receipt,episode,final=True)
        episode['sections']['intro']['script']='Different words.'
        with self.assertRaisesRegex(ValueError,'trace incomplete'):
            checked_narration_receipt(receipt,episode)
        receipt['renderer_revision']='e'*64
        with self.assertRaisesRegex(ValueError,'different Studio'):
            checked_narration_receipt(receipt,episode)

    def test_draft_rejects_final_and_incomplete_scene_receipt(self):
        with self.assertRaisesRegex(ValueError,'draft profile'):
            checked_draft('video.mp4',self.receipt,self.episode,self.bindings)
        self.episode['render_profile']['name']='draft'
        receipt={'status':'draft_rendered_not_published',
                 'identity':review_identity(self.episode,self.bindings),'scenes':[]}
        with self.assertRaisesRegex(ValueError,'incomplete or out of order'):
            checked_draft('video.mp4',receipt,self.episode,self.bindings)

    @patch('video_studio.private_delivery.checked_draft',side_effect=ValueError('bad draft'))
    def test_invalid_draft_never_calls_youtube(self,check):
        with self.assertRaises(ValueError):self.deliver_draft()
        self.api.assert_not_called()

    def test_seo_metadata_both_profiles(self):
        for draft in (False,True):
            package=delivery_package('video.mp4',self.episode,'2026-2027','test-marker',draft_review=draft)
            meta=package['metadata']
            self.assertLessEqual(len(meta['title']),100)
            self.assertLessEqual(len(meta['description']),5000)
            self.assertIn('#FantasyPremierLeague',meta['description'])
            self.assertIn('#FPLGW16',meta['description'])
            self.assertIn('Expected points over the next six gameweeks',meta['description'])
            self.assertIn('test-marker',package['upload_tags'])
            self.assertLessEqual(sum(len(t)+1+(2 if ' ' in t else 0) for t in package['upload_tags']),500)
            self.assertEqual('DRAFT REVIEW' in meta['title'],draft)
