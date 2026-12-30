"""Real Chromium checks for the script route, both profiles; no network or upload."""
import base64
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image

from day2.script_presentation import branding, check_layout, page, player_panel
from day2.script_video import Bad, preflight_html_scenes, slide
from day2.script_theme import script_fonts
from day2.script_narration import fixture_ranking, fixture_commentary
from day2.test_script_presentation import schedule


def main():
    from playwright.sync_api import sync_playwright
    root = Path(__file__).resolve().parents[1]
    brand = branding(root)
    # Header logos have fixed native dimensions. Downsample only the test data
    # URIs to their 2x display bounds to avoid retransmitting megabytes per case.
    for key, bounds in (('logo',(600,184)),('league',(480,184))):
        with Image.open(io.BytesIO(base64.b64decode(brand[key].split(',',1)[1]))) as source:
            source.thumbnail(bounds,Image.Resampling.LANCZOS)
            out = io.BytesIO()
            source.save(out,format='PNG')
            brand[key] = 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()
    fonts = [base64.b64encode(path.read_bytes()).decode() for path in script_fonts()]
    # Player/crest fixtures are deliberately small; repeating the multi-megabyte
    # channel logo as every opponent crest is not representative of production.
    temp = TemporaryDirectory()
    sample = Path(temp.name) / 'player.png'
    Image.open(root / '1.png').convert('RGBA').resize((100,100)).save(sample)
    record = dict(path=str(sample), sha256=hashlib.sha256(sample.read_bytes()).hexdigest())
    p = dict(id=1, first_name='Alexanderson', second_name='Longname Example', web_name='A.Longname Example', now_cost=87)
    row = schedule(1, 1, 4.5, double=True)
    row['weeks'][1].update(status='blank', fixtures=[], xpts=0.)
    assets = dict(players={1: dict(player_id=1, player_code=101, team_id=1, club_code=101, portrait=record, crest=record)})
    panel = player_panel(p, row, assets)
    teams = [dict(id=i, code=100+i, name=f'Example Athletic Club {i}', short_name=f'C{i}') for i in range(1, 21)]
    ranked = fixture_ranking({i: schedule(i,i,1+i/5) for i in range(1,21)}, teams)
    fixture_commentary(ranked)
    values = dict(name='Alexanderson Longname Example', total_points=123, ownership=23.4, price=8.7,
                  form=5.2, last5_starts=5, last5_ga=3, last5_xgi=2.48, xg=4.3, xa=2.4, defcon90=8.4,
                  next_mins=80, next_xpts=5.2, next5_xpts=23.7)
    # The production forecast scene contains the selected cohort, not just the
    # three headline metrics. Exercise the maximum five peers and real crests/
    # recent matches that were absent from the original synthetic fixture.
    peers = [{**p, 'id':i, 'second_name':f'Longname Example {i}', 'web_name':f'A.Longname Example {i}'} for i in range(1,6)]
    rows = {i:schedule(i,i,4.5) for i in range(1,6)}
    chapter_assets = {'players':{i:dict(player_id=i,player_code=100+i,team_id=i,club_code=100+i,
                                      portrait=record,crest=record) for i in range(1,6)},
                      'crests':{100+i:record for i in range(1,21)}}
    ctx = dict(gw=20, weeks=list(range(20,26)), fixture_ranking=ranked,
               names={k:[f'Alexanderson Longname Example {i}' for i in range(1,6)] for k in ('BUY','SELL','HOLD')},
               picked={k:peers for k in ('BUY','SELL','HOLD')}, rows=rows,
               roster={'teams':[dict(id=1,code=101,name='Example Athletic',short_name='ABC')]},
               history={1:[dict(kickoff_time=f'2026-12-{10+i:02d}',total_points=i-2,opponent_team=1,
                                was_home=not i%2,round=15+i) for i in range(5)]},
               assets=chapter_assets, clubs={i:f'C{i}' for i in range(1,21)}, section=1, deadline='2027-01-01 18:30 UTC')
    tags = ('stats','chart','xgdc','fixtures','xpts','forecast','verdict')
    checks = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for scale in (1,2):
            tab = browser.new_page(viewport=dict(width=1920,height=1080),device_scale_factor=scale)
            for fixture_row in (schedule(1,1,4.5), row):
                for week in fixture_row['weeks']:
                    for fixture in week['fixtures']:
                        fixture['opponent_club_code']=101
                panel=player_panel(p,fixture_row,{**assets,'crests':chapter_assets['crests']})
                for key in ('BUY','SELL','HOLD'):
                    for tag in tags:
                        title, content = slide(tag, '', ctx, key, values, fixture_row)
                        tab.set_content(page(title,content,'Forecast estimates for layout testing only. '*3,fonts,brand,20,panel,chapter=key.lower()))
                        tab.evaluate('document.fonts.ready')
                        tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
                        try:
                            check_layout(tab)
                        except ValueError as exc:
                            raise ValueError(f"{tag}/{key}/scale{scale}: {exc}") from exc
                        tab.evaluate('document.getAnimations().forEach(a=>{a.pause();a.currentTime=2000})')
                        assert tab.locator('.portrait').is_visible() and tab.locator('.crest').is_visible()
                        assert tab.locator('.week').count()==5
                        assert tab.locator('.crest').bounding_box()['width'] >= 110
                        assert tab.locator('.opponent-crest').count() >= 4
                        if tag == 'forecast':
                            assert tab.locator('.peer-table tr').count()==6
                            assert tab.locator('.forecast-summary .evidence-metric').count()==3
                        geometry=tab.evaluate('''() => {
                            const r=s=>document.querySelector(s).getBoundingClientRect().toJSON();
                            return {portrait:r('.portrait'),panel:r('.player-panel'),crest:r('.crest'),
                                    name:r('h2'),weeks:r('.five-weeks'),footer:r('.footer-safe-area'),caption:r('.caption')};
                        }''')
                        self_right=geometry['panel']
                        assert self_right['x']>=1200 and self_right['bottom']<=geometry['footer']['y']
                        assert geometry['portrait']['height']==(328 if fixture_row is row else 388)
                        assert geometry['crest']['x']>=geometry['portrait']['right']
                        assert geometry['crest']['y']>=geometry['portrait']['y']
                        assert geometry['crest']['bottom']<=geometry['portrait']['bottom']
                        assert geometry['portrait']['bottom']<=geometry['name']['y']+2
                        assert geometry['name']['bottom']<=geometry['weeks']['y']
                        assert geometry['caption']['right']<=self_right['x']
                        assert geometry['footer']['height']==96
                        checks += 1
            for tag in ('fdr_targets','fdr_avoids','board','deadline','agenda','section','subscribe'):
                title,content=slide(tag,'',ctx,None,None,None)
                tab.set_content(page(title,content,'Fixture schedules: five-week attacking difficulty.',fonts,brand,20))
                tab.evaluate('document.fonts.ready')
                tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
                check_layout(tab)
                checks += 1
            # Real chapter intros have every selected portrait, crest and xPts.
            for number,key in ((2,'buy'),(4,'sell'),(6,'hold')):
                title,content=slide('section','',dict(ctx,section=number),None,None,None)
                tab.set_content(page(title,content,'The next transfer targets and evidence.',fonts,brand,20,chapter=key))
                tab.evaluate('document.fonts.ready')
                tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
                check_layout(tab)
                assert tab.locator('.chapter-player').count()==5
                assert tab.locator('.chapter-portrait').count()==5
                assert tab.locator('.chapter-crest').count()==5
                checks += 1
            title,content=slide('board','',ctx,None,None,None)
            tab.set_content(page(title,content,'The complete episode verdict.',fonts,brand,20,chapter='closing'))
            tab.evaluate('document.fonts.ready')
            tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
            check_layout(tab)
            assert tab.locator('.closing-board .chapter-player').count()==15
            assert tab.locator('.closing-board .chapter-crest').count()==15
            checks += 1
            keeper_row={**row,'position':1}
            keeper_values={**values,'position':'goalkeeper','keeper_saves':32,'keeper_cs':4,'keeper_gc':17,
                           'last5_saves':12,'last5_cs':2,'last5_gc':5}
            keeper_panel=player_panel(p,keeper_row,{**assets,'crests':chapter_assets['crests']})
            for tag in ('chart','xgdc'):
                title,content=slide(tag,'',ctx,'BUY',keeper_values,keeper_row)
                assert 'Expected goals' not in content and 'Goals + assists' not in content and 'xG + xA' not in content
                assert 'Clean sheets' in content and ('Saves' in content or 'saves' in content)
                tab.set_content(page(title,content,'Goalkeeper evidence only.',fonts,brand,20,keeper_panel,chapter='buy'))
                tab.evaluate('document.fonts.ready')
                tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
                check_layout(tab);checks+=1
            example = dict(tag='forecast',say='Verified forecast and comparison. '*4,key='BUY',v=values,row=row,p=p)
            count=preflight_html_scenes(tab,[dict(number=3,scenes=[example,dict(tag='card')])],
                                        ctx,ctx['names'],{1:panel},fonts,brand)
            assert count==1
            checks += 1
            long_peers = [{**q,'second_name':f'Maximilian Longname Example Extra {i}',
                           'web_name':f'A.Maximilian Longname Example Extra {i}'} for i,q in enumerate(peers,1)]
            long_ctx = {**ctx,'picked':{**ctx['picked'],'BUY':long_peers}}
            assert preflight_html_scenes(tab,[dict(number=3,scenes=[example])],
                                         long_ctx,ctx['names'],{1:panel},fonts,brand)==1
            assert tab.locator('.peer-table tr').count()==6
            checks += 1
            # Ensure preflight's settled measurement has not disabled animation.
            tab.evaluate('document.getAnimations().forEach(a=>{a.pause();a.currentTime=0})')
            assert float(tab.locator('.forecast-summary .evidence-metric').first.evaluate('e=>getComputedStyle(e).opacity')) < 1
            tab.evaluate('document.getAnimations().forEach(a=>{a.pause();a.currentTime=2000})')
            assert float(tab.locator('.forecast-summary .evidence-metric').first.evaluate('e=>getComputedStyle(e).opacity')) == 1
            # Preserve the old no-history fallback and smaller selection groups.
            fallback = {**ctx,'history':{},'picked':{**ctx['picked'],'BUY':peers[:1]}}
            assert preflight_html_scenes(tab,[dict(number=3,scenes=[{**example,'tag':'chart'},example])],
                                         fallback,ctx['names'],{1:panel},fonts,brand)==2
            assert tab.locator('.peer-table tr').count()==2
            checks += 2
            # Strict preflight must still reject a broken layout; do not weaken the gate.
            oversized = dict(example,tag='forecast')
            from unittest.mock import patch
            with patch('day2.script_video.slide',return_value=('Test oversized', '<div style="height:950px">Overflow</div>')):
                try:
                    preflight_html_scenes(tab,[dict(number=3,scenes=[oversized])],
                                          ctx,ctx['names'],{1:panel},fonts,brand)
                except Bad as exc:
                    assert 'Scene 1 [forecast]' in str(exc)
                else:
                    raise AssertionError('Oversized HTML passed preflight')
            checks += 1
            tab.close()
        browser.close()
    temp.cleanup()
    print(f'{checks} script-route Chromium layouts passed: Buy/Sell/Hold, draft/final, ordinary/double/blank weeks, original rails.')


if __name__ == '__main__':
    main()
