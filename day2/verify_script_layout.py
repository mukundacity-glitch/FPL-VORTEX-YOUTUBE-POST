"""Real Chromium checks for the script route, both profiles; no network or upload."""
import base64
import hashlib
from pathlib import Path

from day2.script_presentation import branding, check_layout, page, player_panel
from day2.script_video import slide
from day2.script_narration import fixture_ranking, fixture_commentary
from day2.test_script_presentation import schedule


def main():
    from playwright.sync_api import sync_playwright
    root = Path(__file__).resolve().parents[1]
    brand = branding(root)
    fonts = [base64.b64encode((root / path).read_bytes()).decode() for path in
             ('day3/assets/fonts/BarlowCondensed-Bold.ttf', 'day2/assets/Inter.ttf')]
    record = dict(path=str(root / '1.png'), sha256=hashlib.sha256((root / '1.png').read_bytes()).hexdigest())
    p = dict(id=1, first_name='Alexanderson', second_name='Longname Example', web_name='A.Longname Example')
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
    ctx = dict(gw=20, weeks=list(range(20,26)), fixture_ranking=ranked, names={k:['Example'] for k in ('BUY','SELL','HOLD')},
               section=1, deadline='Example only')
    tags = ('stats','chart','xgdc','fixtures','xpts','forecast','verdict')
    checks = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for scale in (1,2):
            tab = browser.new_page(viewport=dict(width=1920,height=1080),device_scale_factor=scale)
            for fixture_row in (schedule(1,1,4.5), row):
                panel=player_panel(p,fixture_row,assets)
                for key in ('BUY','SELL','HOLD'):
                    for tag in tags:
                        title, content = slide(tag, '', ctx, key, values, fixture_row)
                        tab.set_content(page(title,content,'Forecast estimates for layout testing only.',fonts,brand,20,panel))
                        tab.evaluate('document.fonts.ready')
                        tab.evaluate('Promise.all(Array.from(document.images,i=>i.decode()))')
                        try:
                            check_layout(tab)
                        except ValueError as exc:
                            raise ValueError(f"{tag}/{key}/scale{scale}: {exc}") from exc
                        tab.evaluate('document.getAnimations().forEach(a=>{a.pause();a.currentTime=2000})')
                        assert tab.locator('.portrait').is_visible() and tab.locator('.crest').is_visible()
                        assert tab.locator('.week').count()==5
                        geometry=tab.evaluate('''() => {
                            const r=s=>document.querySelector(s).getBoundingClientRect().toJSON();
                            return {portrait:r('.portrait'),panel:r('.player-panel'),crest:r('.crest'),
                                    name:r('h2'),weeks:r('.five-weeks'),footer:r('.footer-safe-area'),caption:r('.caption')};
                        }''')
                        self_right=geometry['panel']
                        assert self_right['x']>=1200 and self_right['bottom']<=geometry['footer']['y']
                        assert geometry['portrait']['height']==(270 if fixture_row is row else 330)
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
            tab.close()
        browser.close()
    print(f'{checks} script-route Chromium layouts passed: Buy/Sell/Hold, draft/final, ordinary/double/blank weeks, original rails.')


if __name__ == '__main__':
    main()
