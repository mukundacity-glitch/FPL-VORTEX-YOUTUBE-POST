"""Display-only colour contract and no-club-truncation regression tests."""
import unittest
from fpl_fdr.render import metric_band, metric_text, page, table
from fpl_fdr.config import load


class LightCards(unittest.TestCase):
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
            for kind in ('season','rolling','schedule','favourable','goals','cs','calendar','timeline'):
                with self.subTest(kind=kind,count=count):
                    markup=table(payload,[14],assets,config,kind)
                    self.assertEqual(markup.count('<tr data-team='),count)
                    self.assertIn(f'CLUB / {count}',markup)
                    doc=page(payload,[14],assets,config,kind=kind,capture=True,title='TEST')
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
        from fpl_fdr.assets import data_uri
        from PIL import Image
        from io import BytesIO
        config=load()['presentation']
        teams=[{'id':i,'name':f'CLUB {i:02d}','short_name':f'C{i:02d}'} for i in range(1,21)]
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
        payload={'teams':teams,'rows':rows,'gameweeks':weeks,'season':'test',
                 'as_of_utc':'2026-12-04T18:00:00Z','model_version':'test',
                 'events':[{'id':gw,'finished':gw<14} for gw in weeks]}
        buf=BytesIO()
        Image.new('RGB',(32,32),'white').save(buf,format='PNG')
        uri=data_uri(buf.getvalue())
        template=BytesIO()
        Image.new('RGB',(1536,864),'#C6F5FD').save(template,format='PNG')
        assets={'badges':{str(t['id']):uri for t in teams},'vortex':uri,'epl':uri,'background':data_uri(template.getvalue())}
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)
            manifest=export(payload,assets,output,config)
            self.assertEqual(len(list(output.glob('*.html'))),8)
            for image in manifest:
                self.assertEqual(set(image['team_ids']),set(range(1,21)))
                self.assertEqual(image['width']*9,image['height']*16)
                with Image.open(output/image['file']) as png:
                    self.assertEqual(png.size,(image['width'],image['height']))
