"""Fixture swing contract: one source, no fake qualifiers, all export formats."""
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from fpl_fdr.fixture_swing import VIEWS, view, color, GREEN, GREY, RED, page, caption
from fpl_fdr.excel import export
from fpl_fdr.config import load

NS={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

class FixtureSwingTests(unittest.TestCase):
    def payload(self):
        teams=[dict(id=i,name=f'Club {i}',short_name=f'C{i}') for i in range(1,21)]
        rows=[]
        for t in teams:
            for gw in range(15,39):
                tid=t['id']
                rating=4.0
                if tid==1 and 23<=gw<=30:rating=2.8
                if tid==2 and 17<=gw<=22:rating=2.0
                if tid==3 and 28<=gw<=34:rating=3.4
                if tid==4 and (16<=gw<=20 or 28<=gw<=32):rating=3.0
                if tid==5 and 15<=gw<=19:rating=2.0
                if tid==6 and 28<=gw<=32:rating=2.5
                if tid==7 and 28<=gw<=33:rating=2.5
                if tid==6 and gw==30:continue
                rows.append(dict(team_id=tid,team=t['name'],gameweek=gw,fixture_id=len(rows)+1,
                    opponent=f'O{gw}',venue='H',overall_fdr=rating,attack_fdr=rating,
                    defence_fdr=rating,projected_goals=1.2,cs_probability=.25,finished=False))
        rows.append(dict(rows[-1],team_id=7,team='Club 7',gameweek=30,fixture_id=9999,overall_fdr=4.1))
        return dict(teams=teams,rows=rows,gameweeks=list(range(1,39)),preview_gw=16,
                    season='2026-27',as_of_utc='2026-12-15T12:00:00Z',model_version='test',
                    events=[dict(id=w,finished=w<16) for w in range(1,39)],calendar=[],
                    backtest={'selected':'baseline','status':'test'})

    def test_windows_boundary_blanks_doubles_and_distinct_clubs(self):
        p=self.payload()
        full=view(p,VIEWS[0])
        self.assertEqual([(x['team_id'],x['length']) for x in full['targets']],[(1,8),(3,7),(2,6),(4,5)])
        self.assertEqual(len(full['all_runs']),5)
        self.assertEqual(full['targets'][0]['opponents'].count('[H]'),8)
        self.assertEqual([x['team_id'] for x in view(p,VIEWS[1])['targets']],[2,1,4])
        self.assertEqual([x['team_id'] for x in view(p,VIEWS[2])['targets']],[3,4])
        self.assertNotIn(5,[x['team_id'] for x in full['targets']])
        self.assertIn(5,[x['team_id'] for x in view(p,VIEWS[0],start=15)['targets']])
        self.assertEqual(view(p,VIEWS[0],cutoff=1.0)['targets'],[])
        self.assertEqual(view(p,VIEWS[0],start=39)['targets'],[])
        self.assertEqual([color(v) for v in (2,2.01,3,3.5)],[GREEN,GREY,GREY,RED])

    def test_fixture_weighted_average_and_missing_evidence(self):
        p=self.payload()
        p['rows'].append(dict(p['rows'][0],team_id=2,gameweek=20,fixture_id=9998,overall_fdr=3.0))
        target=next(r for r in view(p,VIEWS[0])['targets'] if r['team_id']==2)
        self.assertEqual(target['fixtures'],7)
        self.assertAlmostEqual(target['average'],15/7)
        p['rows'][-1]['overall_fdr']=None
        self.assertNotIn(2,[r['team_id'] for r in view(p,VIEWS[0])['targets']])

    def test_html_and_caption_use_same_data_and_colors(self):
        p=self.payload();config=load()['presentation']
        for spec in VIEWS:
            d=view(p,spec)
            doc=page(d,{'badges':{}})
            self.assertEqual(doc.count('data-swing-club='),20)
            self.assertEqual(doc.count('data-swing-target='),len(d['targets']))
            self.assertIn('Updated weekly',doc)
            first=max(d['first'],d['start'])
            head=doc.split('class="swing-grid"',1)[1].split('</thead>',1)[0]
            self.assertEqual([int(x) for x in __import__('re').findall(r'<th>GW(\d+)</th>',head)],list(range(first,d['last']+1)))
            self.assertIn('#006400',doc)
            self.assertIn('#D1D5DB',doc)
            self.assertIn('#DC2626',doc)
            text=caption(d,config)
            self.assertLessEqual(len(text),280)
            self.assertEqual(text.count('#'),3)

    def test_workbook_has_all_tabs_formulas_cached_ranks_and_conditional_colors(self):
        p=self.payload();config=load()['presentation']
        with tempfile.TemporaryDirectory() as folder:
            path=export(p,Path(folder),config,{'badges':{}})
            with zipfile.ZipFile(path) as z:
                workbook=ET.fromstring(z.read('xl/workbook.xml'))
                names=[s.attrib['name'] for s in workbook.findall('x:sheets/x:sheet',NS)]
                self.assertEqual(names[-3:],[v[1] for v in VIEWS])
                styles=ET.fromstring(z.read('xl/styles.xml'))
                self.assertEqual(styles.find('x:dxfs',NS).attrib['count'],'3')
                for i,spec in enumerate(VIEWS,7):
                    d=view(p,spec)
                    sheet=ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
                    def at(ref):
                        return sheet.find(f'.//x:c[@r="{ref}"]',NS)
                    self.assertEqual(at('B7').find('x:v',NS).text,d['targets'][0]['team'])
                    self.assertEqual(int(at('E7').find('x:v',NS).text),d['targets'][0]['length'])
                    self.assertAlmostEqual(float(at('F7').find('x:v',NS).text),d['targets'][0]['average'])
                    self.assertIn('MATCH',at('B7').find('x:f',NS).text)
                    self.assertIn('Fixture data',at('F45').find('x:f',NS).text)
                    self.assertEqual(len(sheet.findall('x:conditionalFormatting',NS)),4)
                    self.assertEqual(sheet.find('x:dataValidations',NS).attrib['count'],'3')
