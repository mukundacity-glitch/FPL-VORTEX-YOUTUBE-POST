"""Script route regressions: spoken identity, schedule order and persistent evidence."""
import hashlib
import base64
import io
import types
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from day2.script_narration import fixture_commentary, fixture_ranking, player_name, polish, spoken
from day2.script_presentation import branding, page, player_panel, brand_card, footer_artwork
from day2.script_video import slide, plan, upload


def schedule(pid, team, rating, *, blank=False, double=False):
    from video_studio.next6_xpts import fdr_style
    weeks = []
    for gw in range(20, 26):
        f = dict(opponent='ABC', venue='H', xpts=2.4, **fdr_style(rating))
        fixtures = [] if blank and gw == 20 else [f, {**f, 'venue': 'A'}] if double and gw == 20 else [f]
        weeks.append(dict(gw=gw, status='complete' if fixtures else 'blank', fixtures=fixtures,
                          xpts=sum(f['xpts'] for f in fixtures)))
    return dict(player_id=pid, player_code=pid + 100, team_id=team, club_code=team + 100,
                position=3, weeks=weeks)


class NarrationTests(unittest.TestCase):
    def test_initials_expand_using_live_identity_and_clubs_keep_normal_words(self):
        p = dict(id=1, first_name='Alex', second_name='Example', web_name='A.Example')
        roster = dict(elements=[p], teams=[dict(id=1, code=99, name='Example United', short_name='NEW')])
        self.assertEqual(player_name(p), 'Alex Example')
        self.assertEqual(spoken('A.Example, A. Example and A Example at NEW have a new fixture.', roster),
                         'Alex Example, Alex Example and Alex Example at Example United have a new fixture.')
        self.assertEqual(player_name({**p, 'web_name': 'Example'}), 'Example')

    def test_full_club_names_are_idempotent(self):
        roster = dict(elements=[], teams=[dict(id=1, code=2, name='Leeds', short_name='LEE'),
                                         dict(id=2, code=36, name='Brighton', short_name='BHA')])
        text = 'Leeds United host Brighton and Hove Albion. Leeds visit Brighton.'
        output = spoken(text, roster)
        self.assertIn('Leeds United host Brighton and Hove Albion.', output)
        self.assertEqual(output, spoken(output, roster))
        self.assertEqual(spoken('Brighton & Hove Albion are next.',roster),'Brighton and Hove Albion are next.')

    def test_repetition_cleanup_preserves_numbers_and_direction(self):
        self.assertEqual(polish('Sell at 5.2. Sell at 5.2.'), 'Sell at 5.2.')
        lines = [polish('The model projects 5.2 points; hold.', i) for i in range(3)]
        self.assertEqual(len(set(lines)), 3)
        self.assertTrue(all('5.2 points; hold.' in line for line in lines))

    def test_schedule_order_blank_penalty_ties_and_eight_distinct_clubs(self):
        teams = [dict(id=i, code=100+i, name=f'Club {i}', short_name=f'C{i}') for i in range(1, 11)]
        rows = {i: schedule(i, i, 1 + i / 3) for i in range(1, 11)}
        rows[1] = schedule(1, 1, 1.5, blank=True)
        rows[2] = schedule(2, 2, 1.5, double=True)
        rows[99] = {**schedule(99, 3, 5), 'position': 1}  # defensive FDR must not rank attacks
        ranked = fixture_ranking(rows, teams)
        self.assertEqual(ranked[0]['team_id'], 2)
        self.assertGreater(next(r['score'] for r in ranked if r['team_id'] == 1), 1.5)
        targets, avoids = fixture_commentary(ranked)
        selected = ranked[:5] + list(reversed(ranked[-3:]))
        self.assertEqual(len({r['team_id'] for r in selected}), 8)
        self.assertEqual(len({r['reason'] for r in selected}), 8)
        self.assertIn('lowest schedule score', targets)
        self.assertIn('highest rating', avoids)
        self.assertIn('blanks score five', targets)
        brief_targets, brief_avoids = fixture_commentary(ranked, compact=True)
        self.assertIn('favourable', brief_targets)
        self.assertIn('tough', brief_avoids)
        title, content = slide('fdr_targets', targets, {'fixture_ranking': ranked}, None, None, None)
        self.assertIn('Top five', title)
        self.assertIn('five-week mean', content)
        self.assertNotIn('GW25', content)

    def test_repeated_fixture_only_sections_cannot_send_empty_clips_to_ffmpeg(self):
        teams = [dict(id=i, code=100+i, name=f'Club {i}', short_name=f'C{i}') for i in range(1,11)]
        ranked = fixture_ranking({i:schedule(i,i,1+i/3) for i in range(1,11)}, teams)
        data = dict(gw=20, picked={k:[] for k in ('BUY','SELL','HOLD')}, fixture_ranking=ranked,
                    roster=dict(elements=[],teams=teams))
        sections = [dict(number=i,blocks=[[dict(tag='fdr',say='Old generic fixture line.',doubt=False)]]) for i in (1,2)]
        _, ready = plan({}, sections, data)
        self.assertEqual(len(ready), 1)
        self.assertEqual([s['tag'] for s in ready[0]['scenes']], ['fdr_targets','fdr_avoids'])
        sections = [dict(number=1,blocks=[[dict(tag='agenda',say='Today.',doubt=False)]])]
        _, ready = plan({}, sections, data)
        self.assertEqual([s['tag'] for s in ready[0]['scenes']], ['agenda','fdr_targets','fdr_avoids'])


class PanelTests(unittest.TestCase):
    def test_footer_uses_current_repository_logo_without_touching_source_assets(self):
        from PIL import Image
        with TemporaryDirectory() as temp:
            root=Path(temp)
            Image.new('RGBA',(1728,576),'#12dbef').save(root/'1.png')
            Image.new('RGBA',(2152,195),'#151729').save(root/'3.png')
            before=(root/'3.png').read_bytes()
            footer=footer_artwork(root)
            self.assertEqual(footer.getpixel((200,100)),(18,219,239,255))
            self.assertEqual(footer.getpixel((200,175)),(21,23,41,255))
            self.assertEqual((root/'3.png').read_bytes(),before)

    def test_script_hero_average_xpts_is_one_decimal_and_shared_default_is_preserved(self):
        from PIL import Image, ImageDraw
        from video_studio.master_player_card import draw_master_card
        root=Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp:
            temp=Path(temp);asset=temp/'asset.png'
            Image.new('RGBA',(100,100),'#f5e000').save(asset)
            row=schedule(1,1,2.5)
            for week in row['weeks']:
                for fixture in week['fixtures']:fixture['opponent_club_code']=101
            row.update(name='Example Player',price=6.4,avg_xpts=4.75,total_xmins=524,total_xpts=28.5)
            kw=dict(profile='draft',portrait=asset,crest=asset,logo=asset,opponent_crests={101:asset},
                    name_font=root/'day3/assets/fonts/BarlowCondensed-Bold.ttf',body_font=root/'day2/assets/Inter.ttf',
                    club_color='#315a96',club_abbreviation='ABC',elapsed=20)
            original_text=ImageDraw.ImageDraw.text
            with patch.object(ImageDraw.ImageDraw,'text',autospec=True,side_effect=original_text) as drawn:
                draw_master_card(row,**kw)
                self.assertIn('4.75',[call.args[2] for call in drawn.call_args_list])
                drawn.reset_mock()
                draw_master_card(row,xpts_decimals=1,**kw)
                labels=[call.args[2] for call in drawn.call_args_list]
                self.assertIn('4.8',labels)
                self.assertNotIn('4.75',labels)
            self.assertEqual(row['avg_xpts'],4.75)

    def test_larger_hero_portrait_preserves_everything_outside_photo_slot(self):
        from PIL import Image, ImageDraw, ImageChops
        from video_studio.master_player_card import draw_master_card
        root=Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp:
            temp=Path(temp); portrait=temp/'portrait.png';crest=temp/'crest.png'
            im=Image.new('RGBA',(500,500)); ImageDraw.Draw(im).rectangle((210,280,290,480),fill='#ef19d1');im.save(portrait)
            Image.new('RGBA',(100,100),'#f5e000').save(crest)
            row=schedule(1,1,2.5)
            for w in row['weeks']:
                for f in w['fixtures']:f['opponent_club_code']=101
            row.update(name='Example Player',price=6.4,avg_xpts=4.75,total_xmins=524,total_xpts=28.5)
            kw=dict(profile='final',portrait=portrait,crest=crest,logo=crest,opponent_crests={101:crest},
                    name_font=root/'day3/assets/fonts/BarlowCondensed-Bold.ttf',body_font=root/'day2/assets/Inter.ttf',
                    club_color='#315a96',club_abbreviation='ABC',elapsed=20)
            before=draw_master_card(row,**kw)
            after=draw_master_card(row,fill_portrait=True,**kw)
            difference=ImageChops.difference(before,after).getbbox()
            self.assertIsNotNone(difference)
            self.assertTrue(105 <= difference[0] < difference[2] <= 1335)
            self.assertTrue(190 <= difference[1] < difference[3] <= 1340)
            # The actual visible subject grows to fill the tall slot, rather than
            # merely expanding an empty/transparent image element.
            for image, minimum in ((before,150),(after,1000)):
                mask=image.crop((105,190,1335,1340)).point(lambda x: x)
                pixels=mask.load();ys=[]
                for y in range(mask.height):
                    if any(pixels[x,y]==(239,25,209) for x in range(mask.width)):ys.append(y)
                self.assertGreater(max(ys)-min(ys),minimum)

    def test_double_and_blank_keep_each_fixture_xpts_below_colour_and_identity_is_checked(self):
        from PIL import Image
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'official.png'
            Image.new('RGBA', (100, 100), 'red').save(path)
            record = dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            p = dict(id=1, first_name='Alex', second_name='Example', web_name='A.Example')
            row = schedule(1, 1, 4.5, double=True)
            row['weeks'][1].update(status='blank', fixtures=[], xpts=0.)
            a = dict(players={1: dict(player_id=1, player_code=101, team_id=1, club_code=101,
                                     portrait=record, crest=record)})
            panel = player_panel(p, row, a)
            self.assertIn('Alex Example', panel)
            self.assertIn('data-player-id="1"', panel)
            self.assertEqual(panel.count('<label>GW'), 5)
            self.assertEqual(panel.count('2.4 xPts'), 5)  # DGW two + three singles
            self.assertIn('BLANK', panel)
            self.assertIn('color:#ffffff', panel)
            self.assertNotIn('GW25', panel)
            a['players'][1]['team_id'] = 2
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                player_panel(p, row, a)

    def test_all_html_pages_keep_header_and_reserve_empty_footer_lane(self):
        root = Path(__file__).resolve().parents[1]
        brand = branding(root)
        text = page('Test analysis', '<div>Evidence</div>', 'Caption', ['', ''], brand, 20)
        for key in ('logo', 'league'):
            self.assertIn(brand[key], text)
        self.assertNotIn(brand['footer'], text)
        self.assertIn('footer-safe-area', text)
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(brand['footer'].split(',')[1]))) as footer:
            self.assertGreater(footer.width / footer.height, 8)  # Near-transparent padding cannot shrink the handles.


class PrivateDeliveryTests(unittest.TestCase):
    def test_script_upload_checks_destination_and_reads_back_private_identity(self):
        client = MagicMock()
        client.channels().list().execute.return_value = {'items':[{'id':'expected-channel'}]}
        client.videos().insert().next_chunk.return_value = (None, {'id':'uploaded-video'})
        modules = {name:types.ModuleType(name) for name in ('google','google.oauth2','google.oauth2.credentials',
                    'googleapiclient','googleapiclient.discovery','googleapiclient.http')}
        modules['google.oauth2.credentials'].Credentials = MagicMock()
        modules['googleapiclient.discovery'].build = MagicMock(return_value=client)
        modules['googleapiclient.http'].MediaFileUpload = MagicMock()
        env = dict(YOUTUBE_OAUTH_REFRESH_TOKEN='test-refresh',YOUTUBE_OAUTH_CLIENT_ID='test-client',
                   YOUTUBE_OAUTH_CLIENT_SECRET='test-secret',YOUTUBE_CHANNEL_ID='expected-channel',GITHUB_RUN_ID='123')
        with patch.dict('sys.modules',modules), patch.dict('os.environ',env,clear=True), \
             patch('day2.youtube._confirm_private') as confirm:
            upload(Path('/tmp/test-video.mp4'),20)
            call=client.videos().insert.call_args.kwargs
            self.assertEqual(call['body']['status']['privacyStatus'],'private')
            self.assertFalse(call['notifySubscribers'])
            confirm.assert_called_once_with(client,'uploaded-video',channel_id='expected-channel',
                run_tag='fplv-day2-run-123',expected_title='FPL GW20: Who to Buy, Sell and Hold | FPL VORTEX')
            confirm.side_effect=RuntimeError('Private verification failed')
            with self.assertRaisesRegex(RuntimeError,'verification failed'):
                upload(Path('/tmp/test-video.mp4'),20)


if __name__ == '__main__':
    unittest.main()
