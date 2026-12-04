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
            for kind in ('season','rolling','schedule','favourable','goals','cs'):
                with self.subTest(kind=kind,count=count):
                    markup=table(payload,[14],assets,config,kind)
                    self.assertEqual(markup.count('<tr data-team='),count)
                    self.assertIn(f'CLUB / {count}',markup)
                    doc=page(payload,[14],assets,config,kind=kind,capture=True,title='TEST')
                    self.assertIn('GOALS 1.01–1.09 GREY',doc)
                    self.assertIn('#d9ebf9',doc)
