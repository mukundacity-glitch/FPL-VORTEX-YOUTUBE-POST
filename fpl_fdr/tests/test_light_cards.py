"""Display-only colour contract and no-club-truncation regression tests."""
import unittest
from fpl_fdr.render import metric_band, metric_text, page, table, fixture_cell, competition_label
from fpl_fdr.config import load


class LightCards(unittest.TestCase):
    def test_competition_ranks_are_independent(self):
        import re
        teams=[{'id':1,'name':'Alpha','short_name':'ALP'},
               {'id':2,'name':'Beta','short_name':'BET'},
               {'id':3,'name':'Unknown','short_name':'UNK'}]
        rows=[]
        for i,a,d in ((1,1,5),(2,4,1)):
            rows.append({'team_id':i,'gameweek':16,'fixture_id':i,
                         'opponent':'OPP','venue':'H','attack_fdr':a,'defence_fdr':d,
                         'overall_fdr':(a+d)/2,'kickoff':'2026-12-19T15:00:00Z',
                         'projected_goals':1.5,'cs_probability':.3})
        payload={'teams':teams,'rows':rows,'gameweeks':[16],'season':'2026-27',
                 'as_of_utc':'2026-12-15T12:00:00Z','model_version':'test',
                 'display_next_matches':6}
        assets={'badges':{},'vortex':'','epl':''}
        config=load()['presentation']
        for mode,expected in (('attack',['1','2','3']),('defence',['2','1','3']),
                              ('overall',['2','1','3'])):
            with self.subTest(mode=mode):
                markup=table(payload,[16],assets,config,'calendar',mode)
                self.assertEqual(re.findall(r'<tr data-team="(\d+)"',markup),expected)
        doc=page(payload,[16],assets,config,kind='calendar')
        for mode in ('overall','attack','defence'):
            self.assertIn(f'data-panel="{mode}"',doc)
            self.assertIn(f'data-mode="{mode}"',doc)
        capture=page(payload,[16],assets,config,kind='calendar',capture=True)
        self.assertNotIn('data-panel="attack"',capture)
        self.assertEqual(re.findall(r'<tr data-team="(\d+)"',capture),['2','1','3'])

    def test_bands(self):
        for metric, pairs in {
            'fdr': [(1,'green'),(2.65,'green'),(2.7,'cyan'),(3.55,'cyan'),(3.6,'grey'),(4.05,'grey'),(4.1,'red'),(5,'red')],
            'goals': [(0,'red'),(.605,'red'),(.61,'grey'),(1.05,'grey'),(1.09,'grey'),(1.1,'cyan'),(1.505,'cyan'),(1.51,'green')],
            'cs': [(0,'red'),(.155,'red'),(.16,'grey'),(.285,'grey'),(.29,'cyan'),(.405,'cyan'),(.41,'green')]
        }.items():
            for value, expected in pairs:
                with self.subTest(metric=metric,value=value):
                    self.assertEqual(metric_band(metric,value),expected)
            self.assertEqual(metric_band(metric,None),'unknown')
        self.assertEqual(metric_text('fdr',2.65),'2.6')
        self.assertEqual(metric_text('cs',.285),'28%')

    def test_every_club_on_each_board(self):
        config=load()['presentation']
        for count in (20,29):
            teams=[{'id':i,'name':f'Club {i}','short_name':f'T{i}'} for i in range(1,count+1)]
            payload={'teams':teams,'rows':[],'gameweeks':[14],'season':'test',
                     'as_of_utc':'2026-12-04T18:00:00Z','model_version':'test'}
            assets={'badges':{},'vortex':'','epl':''}
            for kind in ('season','rolling','calendar'):
                with self.subTest(kind=kind,count=count):
                    markup=table(payload,[14],assets,config,kind)
                    self.assertEqual(markup.count('<tr data-team='),count)
                    self.assertIn('# / CLUB' if kind=='calendar' else f'CLUB / {count}',markup)
                    doc=page(payload,[14],assets,config,kind=kind,capture=True,title='TEST')
                    if kind=='rolling':
                        self.assertIn('GOALS 1.01–1.09 GREY',doc)
                    self.assertIn('#C6F5FD',doc)


    def test_browser_export_full_roster(self):
        """Exercise the production renderer with a deterministic full-season roster."""
        import os
        if os.environ.get('FPL_FDR_TEST_BROWSER') != '1':
            self.skipTest('browser regression runs in FPL-FDR CI')
        import tempfile
        from datetime import datetime, timedelta, timezone
        from pathlib import Path
        from fpl_fdr.render import export
        from fpl_fdr.assets import data_uri, load as load_assets
        from PIL import Image
        from io import BytesIO
        config=load()['presentation']
        teams=[{'id':i,'name':f'CLUB {i:02d}','short_name':f'C{i:02d}'} for i in range(1,21)]
        teams[0]['name'] = 'Nottingham Forest'
        weeks=list(range(1,39))
        rows=[]
        for team in teams:
            for gw in weeks:
                rows.append({'team_id':team['id'],'gameweek':gw,'team':team['name'],
                             'opponent':'ABC','venue':'H','overall_fdr':2.5,'attack_fdr':2,
                             'defence_fdr':3,'official_fdr':3,'projected_goals':1.6,
                             'projected_goals_against':1.2,'win_probability':.4,
                             'draw_probability':.3,'loss_probability':.3,'cs_probability':.3,
                             'kickoff':(datetime(2026,8,22,15,tzinfo=timezone.utc)+timedelta(days=7*(gw-1))).isoformat(),'rest_days':4,
                             'rest_basis':'PL only','status':'synthetic test','finished':gw<14})
        rows.append(dict(rows[13],opponent='DEF',kickoff=(datetime.fromisoformat(rows[13]['kickoff'])+timedelta(days=2)).isoformat()))
        payload={'teams':teams,'rows':rows,'gameweeks':weeks,'season':'2026-27',
                 'as_of_utc':'2026-12-04T18:00:00Z','model_version':'test',
                 'events':[{'id':gw,'finished':gw<14,'deadline_time':(datetime(2026,8,22,13,tzinfo=timezone.utc)+timedelta(days=7*(gw-1))).isoformat()} for gw in weeks]}
        payload['supplemental_schedule'] = {'events': [
            {'team_codes':['C01'],'type':'EUROPE','competition_code':'UCL',
             'opponent_code':'RMA','opponent':'Real Madrid','venue':'A',
             'start_utc':(datetime.fromisoformat(rows[13]['kickoff'])+timedelta(days=3)).isoformat(),'source':'synthetic test'},
            {'team_codes':['C02'],'type':'FA_CUP','opponent_code':'ABC',
             'opponent':'Test club','venue':'H',
             'start_utc':(datetime.fromisoformat(rows[13]['kickoff'])+timedelta(days=3)).isoformat(),'source':'synthetic test'}
        ]}
        # Dense eight-week calendar, with Europe/cup games sharing busy dates.
        busy_start = datetime.fromisoformat(rows[13]['kickoff'])
        payload['supplemental_schedule']['events'] += [
            {'team_codes':['C03'], 'type':'LEAGUE_CUP', 'competition_code':'EFL',
             'opponent_code':'WWW', 'opponent':'Stress sample', 'venue':'N',
             'start_utc':(busy_start + timedelta(days=i)).isoformat(), 'source':'synthetic test'}
            for i in range(40)
        ]
        payload['supplemental_schedule']['events'].append({
            'team_codes':['C02'], 'type':'EUROPE', 'competition_code':'UEL',
            'opponent_code':'BVB', 'opponent':'Prelude case', 'venue':'A',
            'start_utc':(busy_start-timedelta(days=2)).isoformat(),'source':'synthetic test'
        })
        # Add a short interval to a date that already contains busy rows.
        rows[51].update(rest_days=2.75,short_rest=True,rest_basis='previous listed kickoffs')
        buf=BytesIO()
        Image.new('RGB',(32,32),'white').save(buf,format='PNG')
        uri=data_uri(buf.getvalue())
        rows.append(dict(rows[13],opponent='GHI',kickoff=(datetime.fromisoformat(rows[13]['kickoff'])+timedelta(days=4)).isoformat()))
        with tempfile.TemporaryDirectory() as directory:
            output=Path(os.environ.get('FPL_FDR_TEST_PREVIEW_DIR', directory))
            assets = load_assets(None, Path(directory)/'assets', [], config)
            assets['badges'] = {str(t['id']):uri for t in teams}
            # Assign stable fixture/event identities for the production tomorrow window.
            for i, row in enumerate(rows):
                row.setdefault('fixture_id', i+1)
            for i, event in enumerate(payload['supplemental_schedule']['events']):
                event.setdefault('id', 'test-'+str(i))
            tomorrow_output=Path(directory)/'tomorrow'
            from fpl_fdr.market_board import build as market_build
            from fpl_fdr.probabilities import score_matrix, summary
            import numpy as np
            full=load()
            m=score_matrix(2.0,.8,0.,full['probability'])
            s=summary(m)
            x,y=np.indices(m.shape)
            quotes={i:{'probabilities':[s['home_win'],s['draw'],s['away_win'],float(m[x+y>2.5].sum())],
                       'as_of_utc':'2026-12-04T17:55:00Z','books':3} for i in range(1,11)}
            games=[dict(id=i,event=16,team_h=2*i-1,team_a=2*i,kickoff_time='2026-12-05T15:00:00Z') for i in range(1,11)]
            payload['market_intelligence']=market_build(teams,[dict(id=16,deadline_time='2026-12-05T13:00:00Z')],games,quotes,datetime(2026,12,4,18,tzinfo=timezone.utc),full)
            payload['market_intelligence']['last_market'] = dict(
                gameweek=15, covered=10, expected=10, source="Football-Data.co.uk closing consensus",
                deltas={str(team): (-1 if team % 2 else 1) * .38
                        for team in range(1, 21)})
            self.assertEqual(payload['market_intelligence']['covered'],10)
            future=export(payload,assets,tomorrow_output,config,tomorrow_only=True)
            from fpl_fdr.display_windows import STEMS
            self.assertEqual({x['file'] for x in future},{s+'.png' for s in STEMS})
            self.assertEqual(future[0]['weeks'],list(range(1,39)))
            self.assertEqual(future[1]['weeks'],list(range(16,24)))
            with Image.open(tomorrow_output/'05-market-intelligence.png') as market_png:
                self.assertEqual(market_png.size,(2160,3840))
            self.assertIn('Rotation <em>fixture edge</em>',(tomorrow_output/'FPL-FDR.html').read_text())
            self.assertEqual(len(list(tomorrow_output.glob('*-caption.txt'))),len(STEMS))
            self.assertFalse(list(tomorrow_output.glob('*-hashtags.txt')))
            for caption_path in tomorrow_output.glob('*-caption.txt'):
                self.assertEqual(caption_path.read_text().count('#'),3)
                self.assertLessEqual(len(caption_path.read_text()),280)
            self.assertIn('NEXT SIX KNOWN DATED CLUB MATCHES PER TEAM',(tomorrow_output/'FPL-FDR.html').read_text())
            self.assertIn('data-tip=',(tomorrow_output/'FPL-FDR.html').read_text())
            self.assertEqual([p.name for p in tomorrow_output.glob('*.html')],['FPL-FDR.html'])
            manifest=export(payload,assets,output,config)
            self.assertEqual(len(list(output.glob('*.html'))),3)
            self.assertEqual(len(manifest),3)
            self.assertEqual({x['file'] for x in manifest},{'01-full-season.png','02-rolling-8.png','03-all-competitions.png'})
            for image in manifest:
                self.assertEqual(set(image['team_ids']),set(range(1,21)))
                self.assertEqual((image['width'],image['height']), (7680,4320))
                doc = (output/Path(image['file']).with_suffix('.html')).read_text()
                header = doc.split('<header ',1)[1].split('</header>',1)[0]
                self.assertIn('<p class="season-sub">2026/2027</p>', header)
                self.assertIn('<em>', header)
                self.assertNotIn('Updated', header)
                with Image.open(output/image['file']) as png:
                    self.assertEqual(png.size,(image['width'],image['height']))


            from playwright.sync_api import sync_playwright
            from fpl_fdr.render import page
            from fpl_fdr.views import definitions
            with sync_playwright() as play:
                options = {'headless': True, 'args': ['--no-sandbox']}
                if os.environ.get('FPL_FDR_CHROMIUM'):
                    options['executable_path'] = os.environ['FPL_FDR_CHROMIUM']
                browser = play.chromium.launch(**options)
                dashboard=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
                dashboard.goto((tomorrow_output/'FPL-FDR.html').resolve().as_uri())
                self.assertEqual(dashboard.get_by_role('tab').count(),len(STEMS))
                full=dashboard.locator('#panel-01-full-season')
                self.assertEqual(full.locator('#fdr-from').count(),1)
                full.locator('#fdr-from').select_option('20')
                full.locator('#fdr-to').select_option('24')
                self.assertEqual(full.locator('section[data-panel="overall"] thead tr').first.locator('th:visible').count(),7)
                self.assertEqual(full.locator('section[data-panel="overall"] tbody tr:visible').count(),20)
                self.assertTrue(full.locator('section[data-panel="overall"] thead th.sort-ready').first.is_visible())
                self.assertLessEqual(dashboard.evaluate('document.documentElement.scrollWidth'),1440)
                dashboard.set_viewport_size({'width':390,'height':844})
                self.assertTrue(dashboard.locator('#board-picker').is_visible())
                self.assertTrue(full.locator('section[data-panel="overall"] table.card-grid').is_visible())
                self.assertLessEqual(dashboard.evaluate('document.documentElement.scrollWidth'),390)
                dashboard.set_viewport_size({'width':1440,'height':900})
                dashboard.get_by_role('tab',name='Fixture Swing Targets').click()
                self.assertEqual(dashboard.locator('#panel-06-fixture-swing-targets [data-swing-club]').count(),20)
                from fpl_fdr.fixture_swing import VIEWS, view as swing_view
                start=swing_view(payload,VIEWS[0])['start']
                heading=dashboard.locator('#panel-06-fixture-swing-targets .swing-grid thead th').all_inner_texts()
                self.assertEqual([int(value[2:]) for value in heading[1:]],list(range(start,39)))
                self.assertTrue(dashboard.locator('#panel-06-fixture-swing-targets .swing-targets thead th.sort-ready').first.is_visible())
                dashboard.get_by_role('tab',name='Midseason Swing').click()
                self.assertEqual(dashboard.locator('#panel-07-midseason-swing [data-swing-club]').count(),20)
                dashboard.get_by_role('tab',name='Run-In Swing').click()
                self.assertEqual(dashboard.locator('#panel-08-run-in-swing [data-swing-club]').count(),20)
                dashboard.get_by_role('tab',name='Market intelligence').click()
                self.assertEqual(dashboard.locator('#panel-05-market-intelligence [data-market-team]').count(),20)
                self.assertEqual(dashboard.locator('#panel-05-market-intelligence [data-market-match]').count(),10)
                market_panel=dashboard.locator('#panel-05-market-intelligence')
                self.assertEqual(market_panel.locator('[data-market-team] [data-opponent]').count(),20)
                for tid in range(1,21):
                    opponent=tid+1 if tid%2 else tid-1
                    row=market_panel.locator(f'[data-market-team="{tid}"]')
                    self.assertEqual(row.locator(f'[data-opponent="{opponent}"] img').count(),1)
                    self.assertEqual(row.locator('.market-club-main img').count(),1)
                self.assertEqual(market_panel.locator('h1').inner_text(),'MARKET EDGE: GOALS & CLEAN SHEETS')
                self.assertEqual(market_panel.locator('h1').evaluate('e=>getComputedStyle(e).textTransform'),'uppercase')
                from fpl_fdr.market_board import page as market_page
                market_capture=browser.new_page(viewport={'width':2160,'height':3840})
                market_capture.set_content(market_page(payload['market_intelligence'],teams,assets,config,capture=True))
                self.assertEqual(market_capture.locator('[data-market-team] .market-club').first.evaluate('e=>getComputedStyle(e).fontSize'),'64px')
                self.assertEqual(market_capture.locator('[data-market-team] td:not(.market-rank)').first.evaluate('e=>getComputedStyle(e).fontSize'),'66px')
                self.assertEqual(market_capture.locator('.market-opponent').first.evaluate('e=>getComputedStyle(e).whiteSpace'),'nowrap')
                self.assertEqual(market_capture.locator('.market-team-block thead th').nth(2).inner_text(),'Proj\ngoals')
                self.assertEqual(market_capture.locator('.market-opponent').count(),20)
                self.assertEqual(market_capture.locator('.market-team-block').count(),1)
                self.assertEqual(market_capture.locator('[data-market-team]').count(),20)
                self.assertEqual(market_capture.locator('[data-market-match]').count(),10)
                self.assertTrue(market_capture.locator("h1").evaluate(
                    "e=>e.clientHeight<=parseFloat(getComputedStyle(e).lineHeight)+1 && e.getBoundingClientRect().right<=innerWidth"))
                left = market_capture.locator('.market-team-block').bounding_box()
                right = market_capture.locator('.market-score-block').bounding_box()
                self.assertAlmostEqual(left["width"]/(left["width"]+right["width"]),.70,places=2)
                self.assertEqual(market_capture.locator('.market-portrait').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(5, 7, 12)')
                self.assertEqual(market_capture.locator('.market-block td.green').first.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(71, 223, 129)')

                self.assertEqual(market_capture.locator('.market-delta').count(),20)
                self.assertEqual(market_capture.locator('.market-team-block thead th').nth(4).inner_text(),'GW15 xG\nvs market')
                self.assertEqual(market_capture.locator('.market-delta.above').count(),10)
                self.assertEqual(market_capture.locator('.market-delta.below').count(),10)
                self.assertEqual(market_capture.locator('.market-delta.no-compare').count(),0)
                for width in (1920, 390):
                    market_capture.set_viewport_size({'width':width,'height':1080})
                    market_capture.set_content(market_page(payload['market_intelligence'],teams,assets,config))
                    spill = market_capture.locator('.market-team-block :is(th,td)').evaluate_all(
                        "(items) => items.filter(e => e.scrollWidth > e.clientWidth + 2).length")
                    self.assertEqual(spill,0, f'Market cell clipped at {width}px')
                market_capture.close()
                dashboard.get_by_role('tab',name='PL next 6 GWs').click()
                self.assertEqual(dashboard.locator('#panel-04-pl-six-gw section[data-panel="overall"] .gw-head').count(),6)
                dashboard.get_by_role('tab',name='Rotation FDR').click()
                self.assertTrue(dashboard.locator('#panel-02-rotation-fdr').is_visible())
                rotation=dashboard.locator('#panel-02-rotation-fdr')
                self.assertEqual(rotation.locator('section[data-panel="overall"] table.rolling-grid thead tr:first-child th.gw-head').count(),8)
                self.assertIn('AVG',rotation.locator('section[data-panel="overall"] thead tr:first-child th').last.inner_text())
                self.assertIn('FDR',rotation.locator('section[data-panel="overall"] thead tr:first-child th').last.inner_text())
                self.assertFalse(dashboard.locator('#panel-01-full-season').is_visible())
                self.assertEqual(rotation.locator('button[data-mode="attack"]').evaluate('e=>getComputedStyle(e).color'), 'rgb(55, 0, 60)')
                self.assertEqual(rotation.locator('button[data-mode="attack"]').evaluate('e=>getComputedStyle(e).backgroundColor'), 'rgb(255, 255, 255)')
                dashboard.locator('#board-02-rotation-fdr-team-filter').fill('ZZZ NOT A CLUB')
                self.assertTrue(dashboard.locator('#board-02-rotation-fdr-empty-filter').is_visible())
                dashboard.get_by_role('tab',name='All competitions').click()
                self.assertTrue(dashboard.locator('#panel-03-all-competitions').is_visible())
                calendar=dashboard.locator('#panel-03-all-competitions')
                self.assertEqual(calendar.locator('section[data-panel="overall"] .competition-slots .gw-head').count(),6)
                for mode in ('attack','defence','overall'):
                    calendar.locator(f'button[data-mode="{mode}"]').click()
                    self.assertTrue(calendar.locator(f'section[data-panel="{mode}"]').is_visible())
                    self.assertEqual(calendar.locator('tbody tr:visible').count(),20)
                self.assertEqual(calendar.locator('button[aria-pressed="true"]').get_attribute('data-mode'),'overall')
                self.assertIn('|',dashboard.locator('#panel-03-all-competitions .comp-pair').first.inner_text())
                self.assertTrue(dashboard.locator('#panel-03-all-competitions tbody tr:visible').count() >= 20)
                dashboard.locator('#share-board').click()
                self.assertTrue(dashboard.locator('#share-dialog').is_visible())
                self.assertIn('#FPL',dashboard.locator('#share-caption').inner_text())
                with dashboard.expect_download() as received:
                    dashboard.locator('#download-board').click()
                self.assertEqual(received.value.suggested_filename,'03-all-competitions.png')
                dashboard.close()
                tab = browser.new_page(viewport={'width':7680,'height':4320})
                for kind, view, min_font in zip(
                    ('season', 'rolling', 'calendar'), definitions(payload, config), (40, 45, 40)
                ):
                    doc = page(payload, view['weeks'], assets, config, kind=kind, capture=True,
                               title=view['title'], width=7680, height=4320)
                    tab.set_content(doc, wait_until='load')
                    self.assertGreaterEqual(tab.locator('tbody th.team').first.evaluate(
                        'e => parseFloat(getComputedStyle(e).fontSize)'), min_font)
                    self.assertEqual(tab.locator('tbody tr').count(), 20)
                    worst = tab.locator('table').evaluate("""table => {
                        const box = table.closest('.scroll').getBoundingClientRect();
                        const last = table.tBodies[0].lastElementChild.getBoundingClientRect();
                        return last.bottom - box.bottom;
                    }""")
                    self.assertLessEqual(worst, 1)
                    if kind == 'calendar':
                        self.assertGreaterEqual(tab.locator('thead th').count(), 41)
                        empty = tab.locator('td.empty-fixture').first
                        self.assertEqual(empty.inner_text(), '—')
                        self.assertEqual(empty.evaluate('e => getComputedStyle(e).backgroundColor'), 'rgb(29, 52, 74)')
                        self.assertEqual(tab.locator('td.pending-date').count(), 0)
                        self.assertEqual(tab.locator('td.calendar-average').count(), 20)
                        self.assertEqual(tab.locator('th.lead-in').count(), 1)
                        self.assertIn('CUP', tab.locator('th.lead-in').inner_text())
                        self.assertEqual(tab.locator('.rest-gap.short').first.inner_text(), '66h')
                        cup = tab.locator('.day-card[data-competition="UCL"]')
                        self.assertEqual(cup.evaluate('e => getComputedStyle(e).backgroundColor'), 'rgb(255, 244, 181)')
                        icon = cup.locator('.cup-icon').bounding_box()
                        self.assertGreaterEqual(icon['width'], 30)
                        card = cup.bounding_box()
                        self.assertLessEqual(icon['y'] + icon['height'], card['y'] + card['height'] + 1)
                browser.close()


    def test_card_order_and_competition_labels(self):
        config=load()['presentation']
        row={'team_id':1,'gameweek':14,'team':'CLUB ONE','opponent':'TOT','venue':'H',
             'overall_fdr':2.0,'attack_fdr':2,'defence_fdr':2,'official_fdr':3,
             'projected_goals':1.48,'projected_goals_against':1.2,
             'win_probability':.4,'draw_probability':.3,'loss_probability':.3,
             'cs_probability':.36,'kickoff':'2026-12-05T15:00:00Z','status':'test'}
        cell=fixture_cell(row,'overall',config,kind='rolling')
        self.assertLess(cell.index('<b>TOT [H]</b>'),cell.index('>2.0</span>'))
        self.assertLess(cell.index('>2.0</span>'),cell.index('>36%</span>'))
        self.assertLess(cell.index('>36%</span>'),cell.index('>1.48</span>'))
        self.assertEqual(cell.count('stack-metric cyan'),2)
        season=fixture_cell(dict(row,finished=True,actual_goals_for=2,actual_goals_against=0),'overall',config,kind='season')
        self.assertIn('<b>TOT[H]</b>',season)
        self.assertNotIn('class="season-metrics"',season)
        self.assertIn('>2.0</span>',season)
        self.assertNotIn('>1.48</span>',season)
        self.assertNotIn('>36%</span>',season)
        self.assertIn('FT 2–0',season)
        self.assertNotIn('<small>FT',season)
        teams=[{'id':1,'name':'CLUB ONE','short_name':'ONE'}]
        payload={'teams':teams,'rows':[row,dict(row,kickoff='2026-12-12T15:00:00Z')],
                 'gameweeks':[14],'supplemental_schedule':{'events':[
                     {'team_codes':['ONE'],'type':'EUROPE','opponent':'Real Madrid',
                      'opponent_code':'RMA','venue':'A','start_utc':'2026-12-09T20:00:00Z','source':'test'}]}}
        rolling=table(payload,[14],{'badges':{}},config,'rolling')
        self.assertIn('colspan="3"',rolling)
        self.assertIn('Σ<br>GOALS',rolling)
        self.assertIn('>2.96</td>',rolling)
        self.assertEqual(rolling.count('data-count="2"'),3)
        self.assertIn('TOT[H]',rolling)
        self.assertLess(rolling.index('>1.48</span>'),rolling.index('>36%</span>'))
        board=table(payload,[14],{'badges':{}},config,'calendar')
        self.assertIn('<b class="cup-matchup">RMA[A]</b>',board)
        self.assertIn('class="cup-icon"',board)
        self.assertIn('class="cup-label">EUR',board)
        self.assertIn('data-type="EUROPE"',board)
        self.assertIn('36%',board)
        self.assertIn('1.48',board)

    def test_verified_competition_and_blank_codes(self):
        for kind, event, code in [
            ('EUROPE', {'competition_name':'UEFA Champions League'}, 'UCL'),
            ('EUROPE', {'competition_code':'UEL'}, 'UEL'),
            ('EUROPE', {'competition_code':'UECL'}, 'UEC'),
            ('EUROPE', {}, 'EUR'),
            ('FA_CUP', {}, 'FAC'), ('LEAGUE_CUP', {}, 'EFL'),
            ('CHAMPIONSHIP', {}, 'CHP'), ('INTERNATIONAL', {}, 'INT'),
            ('CLUB_WORLD_CUP', {}, 'CWC'), ('COMMUNITY_SHIELD', {}, 'FCS'),
            ('BREAK', {}, 'BRK'), ('unknown', {}, 'TBD')]:
            self.assertEqual(competition_label(kind,event),code)
        teams=[{'id':i,'name':f'Club {i}','short_name':f'T{i}'} for i in range(1,4)]
        row={'team_id':1,'gameweek':14,'team':'Club 1','opponent':'ABC','venue':'H',
             'overall_fdr':2,'projected_goals':1.5,'cs_probability':.3,
             'kickoff':'2026-12-05T15:00:00Z'}
        event={'team_codes':['T1'],'type':'EUROPE','competition_code':'UECL',
               'opponent':'Test','venue':'A','start_utc':'2026-12-06T18:00:00Z','source':'test'}
        payload={'teams':teams,'rows':[row,dict(row,kickoff='2026-12-07T15:00:00Z')],
                 'supplemental_schedule':{'events':[event,dict(event,type='FA_CUP')],
                     'complete_club_coverage':[{'team_code':'T2','from_utc':'2026-12-05T00:00:00Z',
                                               'through_utc':'2026-12-08T00:00:00Z','source':'test'}]}}
        board=table(payload,[14],{'badges':{}},load()['presentation'],'calendar')
        self.assertIn('class="cup-label">UEC</span>',board)
        self.assertIn('class="cup-label">FAC</span>',board)
        self.assertIn('Verified schedule coverage: no match listed',board)
        self.assertIn('No fixture listed for this date; other competitions may be incomplete',board)
        self.assertIn('>—</td>',board)
        self.assertNotIn('>REST</td>',board)
        self.assertNotIn('>TBD</td>',board)

    def test_only_a_known_undated_fixture_has_tbd(self):
        teams = [{'id':i,'name':f'Club {i}','short_name':f'T{i}'} for i in range(1,5)]
        match = {'team_id':1,'gameweek':15,'team':'Club 1','opponent':'T2','venue':'A',
                 'overall_fdr':2,'projected_goals':1.5,'cs_probability':.3}
        rows = [
            dict(match, kickoff='2026-12-12T15:00:00Z'),
            dict(match, team_id=2, opponent='T4', kickoff=None),
            dict(match, team_id=3, kickoff=None, finished=True),
            dict(match, team_id=4, kickoff=None, gameweek=16),
        ]
        payload = {'teams':teams, 'rows':rows, 'gameweeks':[15,16],
                   'calendar':[{'team_id':1, 'gameweek':16, 'unassigned_fixture_ids':[99]}]}
        board = table(payload,[15],{'badges':{}},load()['presentation'],'calendar')
        self.assertEqual(board.count('>TBD</td>'),1)
        self.assertIn('Kickoff date pending: GW15 vs T4',board)
        self.assertIn('DATE<br>PENDING',board)
        self.assertIn('class="fixture-date">12.12</span><br>GW15',board)
        self.assertIn('T2[A]',board)
        self.assertIn('No known fixture awaiting a date',board)
        no_fixture = {**payload, 'rows':[]}
        board = table(no_fixture,[15],{'badges':{}},load()['presentation'],'calendar')
        self.assertIn('NO DATED<br>FIXTURES',board)
        self.assertEqual(board.count('>—</td>'),8)
        self.assertNotIn('TBD',board)
        for kind in ('season','rolling'):
            board = table(no_fixture,[16],{'badges':{}},load()['presentation'],kind)
            self.assertIn('No Premier League fixture assigned to this gameweek',board)
            self.assertNotIn('>TBC</td>',board)

    def test_calendar_lead_in_and_rank_by_visible_pl_average(self):
        teams = [{'id':i,'name':f'Club {i}','short_name':f'T{i}'} for i in (1,2,3)]
        fixture = {'gameweek':15,'opponent':'T3','venue':'H','projected_goals':1.5,'cs_probability':.35}
        rows = [
            dict(fixture,team_id=1,kickoff='2026-12-12T15:00:00Z',overall_fdr=4.0,rest_days=2.8,short_rest=True),
            dict(fixture,team_id=1,kickoff='2026-12-17T15:00:00Z',overall_fdr=2.0),
            dict(fixture,team_id=2,kickoff='2026-12-12T20:00:00Z',overall_fdr=2.2),
            dict(fixture,team_id=2,kickoff=None,overall_fdr=5.0),
        ]
        a = {'badges':{}}
        e = {'team_codes':['T1'],'type':'EUROPE','competition_code':'UCL','venue':'H','opponent':'Real Madrid','source':'test'}
        p = {'teams':teams,'rows':rows,'gameweeks':[15], 'supplemental_schedule':{'events':[
            dict(e,start_utc='2026-12-09T20:00:00Z'),
            dict(e,start_utc='2026-12-03T20:00:00Z'),
            dict(e,type='INTERNATIONAL',start_utc='2026-12-10T20:00:00Z')
        ]}}
        markup = table(p,[15],a,load()['presentation'],'calendar')
        self.assertIn('class="fixture-date">09.12</span><br>CUP',markup)
        self.assertNotIn('CUP/EUR',markup)
        for unused in ('10.12<br>','11.12<br>','03.12<br>'):
            self.assertNotIn(unused,markup)
        self.assertIn('class="rest-gap short"',markup)
        self.assertIn('>67h</span>',markup)
        self.assertIn('AVG<br>FDR',markup)
        self.assertIn('class="calendar-average green">2.2</td>',markup)
        self.assertIn('class="calendar-average cyan">3.0</td>',markup)
        self.assertLess(markup.index('data-team="2"'),markup.index('data-team="1"'))
        self.assertLess(markup.index('data-team="1"'),markup.index('data-team="3"'))
