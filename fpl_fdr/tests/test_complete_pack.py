"""Whole-pack integration, fail-closed inventory, literal Excel data and stable IDs."""
import json
import os
import re
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image
from fpl_fdr.combined import build, deliver, NAME, STEMS
from fpl_fdr.dashboard import build as dashboard
from fpl_fdr.pack_content import COPY
from fpl_fdr.posts import compose, validate, x_length
from xg_reports.run import REPORTS


def write_json(path, doc):
    path.write_text(json.dumps(doc))


class MemoryDrive:
    root = 'same-output-folder'

    def __init__(self):
        self.files = {}
        self.writes = []

    def folder(self, parent, name):
        return parent+'/'+name

    def find(self, parent, name):
        return self.files.get((parent, name))

    def upload(self, parent, path):
        key = (parent, path.name)
        row = self.files.setdefault(key, {'id': str(len(self.files)+1), 'name': path.name, 'mimeType': 'application/octet-stream'})
        self.writes.append((parent, path.name, path.read_bytes()))
        return row.copy()


class CompletePack(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fdr, self.reports, self.output = [self.root/p for p in ('fdr', 'reports', 'pack')]
        self.fdr.mkdir(); self.reports.mkdir()
        now = datetime.now(timezone.utc)
        weeks = list(range(18, 39))
        rows = [dict(team_id=1, gameweek=w, fixture_id=w, overall_fdr=2., opponent='OPP',
                     venue='H', kickoff=(now+timedelta(days=3+(w-18)*7)).isoformat()) for w in weeks]
        payload = dict(preview_gw=18, season='2026-27', as_of_utc=now.isoformat(), generated_at_utc=now.isoformat(),
                       teams=[dict(id=1, name='Example Club', short_name='EXA')], rows=rows, gameweeks=weeks,
                       events=[dict(id=w, deadline_time=(now+timedelta(days=2+(w-18)*7)).isoformat(), finished=False) for w in weeks],
                       market_intelligence=dict(covered=1, matches=[{}], rows=[dict(code='EXA', goals=2., cs=.4)]))
        write_json(self.fdr/'forecasts.json', payload)
        write_json(self.fdr/'state.json', {'season': '2026-27'})
        write_json(self.fdr/'run_summary.json', dict(market_board_covered=1, market_board_scheduled=1))
        docs = {}
        for stem in STEMS:
            Image.new('RGB', (8, 8), 'navy').save(self.fdr/(stem+'.png'))
            docs[stem] = '<html><style>body{background:#051126}</style><main class="board">Existing FDR controls</main></html>'
        (self.fdr/'FPL-FDR.html').write_text(dashboard(docs, self.fdr, {s: 'Old caption' for s in STEMS}))
        with zipfile.ZipFile(self.fdr/'FPL-FDR.xlsx', 'w') as archive:
            archive.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Existing FDR" sheetId="1" r:id="rId1"/></sheets></workbook>')
            archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
            archive.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            archive.writestr('xl/worksheets/sheet1.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1"><f>1+1</f><v>2</v></c></row></sheetData></worksheet>')
        for name in REPORTS:
            folder = self.reports/name
            folder.mkdir()
            Image.new('RGB', (2160, 3840), 'white').save(folder/'1.png')
            (folder/'1.txt').write_text('Original caption #FPL #Stats #GW18')
            meta = dict(gameweek=17, target_gameweek=18, season='2026-27', provisional=False,
                        history_through=17, verified_fixture_count=170, target_gw=18,
                        team_statistics={'rows': [{'short_name': 'EXA', 'pts_per_game': 55.2}]},
                        ranking={'rows': [dict(name='Example', expected_goals_per90=.8, defcon_threshold_hits=9,
                                              matches_played=17, ownership_pct=20., avg_xpts=6.2)]})
            write_json(folder/'1.metadata.json', meta)
            write_json(folder/'status.json', {'current': True, 'checked_utc': now.isoformat()})
            write_json(folder/'1.layout.json', {'data': [{'value': '</script><script>bad()</script>'}]})
            if name in ('GAME_STATE', 'OPPONENT_EXPLOIT'):
                write_json(folder/'1.data.json', {'actual_display_value': 31.25})
            if name in ('xG', 'DEFCON', 'OWNERSHIP', 'NEXT6_XPTS'):
                (folder/'player_comparison.csv').write_text('name,xpts\n=HYPERLINK("bad"),6.2\n')
        folder = self.reports/'GW_TARGETS'
        folder.mkdir()
        write_json(folder/'metadata.json', dict(gameweek=18, season='2026-27', balanced='EXA',
                   captain={'name': 'Example', 'xpts': 6.2}, opta_available=False))
        write_json(folder/'status.json', {'current': True, 'analyses': 3})
        for i in range(1, 4):
            Image.new('RGB', (2160, 3840), 'white').save(folder/f'Analysis {i}.png')
            write_json(folder/f'Analysis {i}.layout.json', {'data': [['EXA', 1.25]]})

    def test_full_inventory_data_and_browser_payload(self):
        files, manifest = build(self.fdr, self.reports, self.output)
        self.assertEqual(len(files), 40)
        self.assertEqual(len(manifest['reports']), 19)
        self.assertEqual({int(n.split('.')[0]) for n in files if n.endswith('.png')}, set(range(1, 20)))
        for path in files.values():
            if path.suffix == '.txt':
                post, count = path.read_text().rstrip('\n').rsplit('\n', 1)
                validate(post)
                self.assertEqual(count, f'Character count: {len(post)}')
                self.assertLessEqual(x_length(post), 280)
        page = files[NAME+'.html'].read_text()
        self.assertEqual(page.count('role="tab" '), 19)
        data = json.loads(page.split('id="board-share-data">')[1].split('</script>')[0])
        self.assertEqual(len(data), 19)
        self.assertTrue(all(len(d['caption']) == 277 for d in data.values()))
        with zipfile.ZipFile(files[NAME+'.xlsx']) as book, zipfile.ZipFile(self.fdr/'FPL-FDR.xlsx') as original:
            self.assertEqual(book.read('xl/worksheets/sheet1.xml'), original.read('xl/worksheets/sheet1.xml'))
            for name in book.namelist():
                ET.fromstring(book.read(name))
            text = '\n'.join(book.read(n).decode() for n in book.namelist() if '/worksheets/pack' in n)
            self.assertIn('market_intelligence', text)
            self.assertIn('31.25', text)
            self.assertIn('HYPERLINK', text)
            self.assertNotIn('<f>HYPERLINK', text)
        drive = MemoryDrive()
        deliver(drive, files, manifest, self.fdr/'state.json', self.output)
        ids = {k: v['id'] for k, v in drive.files.items()}
        deliver(drive, files, manifest, self.fdr/'state.json', self.output)
        self.assertEqual(ids, {k: v['id'] for k, v in drive.files.items()})
        self.assertEqual(len([k for k in drive.files if k[0] == drive.root]), 40)
        self.assertEqual(json.loads(drive.writes[-1][2])['status'], 'delivered')

    def test_missing_report_data_and_wrong_edition_fail_before_output(self):
        (self.reports/'GAME_STATE'/'1.data.json').unlink()
        with self.assertRaisesRegex(ValueError, 'Missing report data'):
            build(self.fdr, self.reports, self.output)
        self.assertFalse(self.output.exists())
        write_json(self.reports/'GW_TARGETS'/'status.json', {'current': False, 'analyses': 3})
        with self.assertRaisesRegex(ValueError, 'disagree'):
            build(self.fdr, self.reports, self.output)

    def test_incomplete_market_preserves_previous_pack(self):
        write_json(self.fdr/'run_summary.json', dict(market_board_covered=0, market_board_scheduled=1))
        self.output.mkdir()
        (self.output/'previous.txt').write_text('keep')
        with self.assertRaisesRegex(ValueError, 'Market report incomplete'):
            build(self.fdr, self.reports, self.output)
        self.assertEqual((self.output/'previous.txt').read_text(), 'keep')

    def test_preflight_ambiguity_prevents_drive_writes(self):
        files, manifest = build(self.fdr, self.reports, self.output)
        drive = MemoryDrive()
        drive.files[(drive.root, NAME+'.xlsx')] = {'mimeType': 'application/vnd.google-apps.spreadsheet'}
        with self.assertRaisesRegex(ValueError, 'native Drive'):
            deliver(drive, files, manifest, self.fdr/'state.json', self.output)
        self.assertEqual(drive.writes, [])

    @unittest.skipUnless(os.getenv('FPL_FDR_TEST_BROWSER') == '1', 'Browser smoke opt-in')
    def test_offline_tabs_keyboard_share_and_download(self):
        from playwright.sync_api import sync_playwright
        files, _ = build(self.fdr, self.reports, self.output)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1920, 'height': 1080})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(files[NAME+'.html'].as_uri())
            tabs = page.get_by_role('tab')
            self.assertEqual(tabs.count(), 19)
            for i in range(19):
                tabs.nth(i).click()
                self.assertEqual(page.locator('[role="tabpanel"]:visible').count(), 1)
            page.get_by_role('button', name='Share active FDR board').click()
            self.assertEqual(len(page.locator('#share-caption').inner_text()), 277)
            with page.expect_download() as download:
                page.locator('#download-board').click()
            self.assertTrue(download.value.suggested_filename.startswith('19.'))
            page.locator('#close-share').click()
            tabs.nth(18).focus(); page.keyboard.press('Home')
            self.assertEqual(tabs.nth(0).get_attribute('aria-selected'), 'true')
            page.set_viewport_size({'width':390,'height':844})
            picker=page.locator('#board-picker')
            self.assertTrue(picker.is_visible())
            self.assertEqual(picker.locator('option').count(),19)
            for option in picker.locator('option').all():
                picker.select_option(option.get_attribute('value'))
                self.assertEqual(page.locator('[role="tabpanel"]:visible').count(),1)
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),390)
            self.assertEqual(errors, [])
            browser.close()


class PostBudget(unittest.TestCase):
    def test_all_topics_short_long_and_provisional_facts(self):
        for gw in (1, 18, 38):
            for title, topic, move, trap, plan in COPY:
                for fact in ('EXA: 2.10 market-projected goals.',
                             'GW1-17 provisional: Example Player 0.84 xG/90.',
                             'No verified current Opta comparison.'):
                    post = compose(gw, title, topic, [fact], move, trap, plan)
                    validate(post)
                    self.assertEqual(len(post), 277)


if __name__ == '__main__':
    unittest.main()
