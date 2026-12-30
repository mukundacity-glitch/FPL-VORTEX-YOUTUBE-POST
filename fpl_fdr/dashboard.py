"""A single offline-capable HTML page for all three production boards."""
import base64
import html
import json
from pathlib import Path

from .fixture_swing import VIEWS as SWING_VIEWS

DASHBOARD_NAME = "FPL-FDR.html"
TABS = (("01-full-season","Full FDR"),("02-rotation-fdr","Rotation FDR"),
        ("03-all-competitions","All competitions"),("04-pl-six-gw","PL next 6 GWs"),("05-market-intelligence","Market intelligence")) + tuple((v[0],v[1]) for v in SWING_VIEWS)

def build(documents, output, captions):
    """Reuse the existing responsive table markup and share the generated PNGs."""
    if tuple(documents) != tuple(slug for slug,_ in TABS):
        raise ValueError("Missing or misordered FDR dashboard boards")
    root=Path(__file__).parent
    # The source page renderer owns this internal markup; no remote HTML is parsed.
    css=next(iter(documents.values())).split("<style>",1)[1].split("</style>",1)[0]
    css+=(root/"dashboard.css").read_text()+"\n"+(root/"swing.css").read_text()
    nav=[];panels=[];payload={}
    for i,(slug,label) in enumerate(TABS):
        raw=documents[slug]
        markup=raw.split("<main ",1)[1].split("</main>",1)[0]
        for name in ("team-filter","sort","empty-filter"):
            markup=markup.replace(f'id="{name}"',f'id="board-{slug}-{name}"')
        hidden="" if i==0 else " hidden"
        nav.append(f'<button id="tab-{slug}" role="tab" aria-controls="panel-{slug}" '
                   f'aria-selected="{str(i==0).lower()}" tabindex="{0 if i==0 else -1}" '
                   f'data-board="{slug}">{label}</button>')
        panels.append(f'<section id="panel-{slug}" role="tabpanel" aria-labelledby="tab-{slug}"'
                      f'{hidden}><main {markup}</main></section>')
        png=(output/(slug+".png")).read_bytes()
        payload[slug]={"filename":slug+".png","caption":captions[slug],
                       "png":base64.b64encode(png).decode("ascii")}
    # Escape '<' in JSON even if a future caption includes a closing script tag.
    logo=base64.b64encode((root/'dashboard-logo.png').read_bytes()).decode('ascii')
    data=json.dumps(payload,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c")
    share_icon='<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 16V3m-5 5 5-5 5 5M4 12v8h16v-8"/></svg>'
    script=(root/"table.js").read_text()+"\n"+(root/"dashboard.js").read_text()
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>FPL VORTEX · FDR dashboard</title><style>'+css+'</style></head><body class="dashboard">'
            '<div class="dashboard-bar"><div class="dashboard-brand">'
            '<img src="data:image/png;base64,'+logo+'" alt="FPL VORTEX">'
            '<div class="brand-motto"><span class="guess">Less Guess work</span><span class="arrow">More Green Arrow</span></div>'
            '<div class="brand-sub">Premier League Analytics. FPL Intelligence.</div></div>'
            '<h1 class="dashboard-title">COMPLETE <span>ANALYTICS</span></h1>'
            '<button type="button" id="share-board" class="share-board" aria-label="Share active FDR board">'+share_icon+' Share</button>'
            '<nav class="dashboard-tabs" role="tablist" aria-label="FDR boards">'+''.join(nav)+'</nav></div>'
            '<div class="dashboard-mobile-tabs" aria-label="Choose report"><button type="button" id="previous-board" aria-label="Previous report">‹</button>'
            '<select id="board-picker" aria-label="Select analytics report"></select><button type="button" id="next-board" aria-label="Next report">›</button></div>'
            +''.join(panels)+'<dialog id="tooltip"><p></p><button id="close-tip">Close</button></dialog>'
            '<dialog id="share-dialog" aria-labelledby="share-title"><h2 id="share-title">Share this board</h2>'
            '<p id="share-caption"></p><p id="share-status" role="status"></p><div class="share-actions">'
            '<button id="share-native">Share image</button><button id="download-board">Download PNG</button>'
            '<button id="copy-caption">Copy caption</button><button id="post-x">Open X composer</button>'
            '<button id="copy-link" hidden>Copy page link</button><button id="close-share">Close</button></div>'
            '<p class="share-help">On supported devices, Share image opens the system share sheet (including installed messaging apps). '
            'Otherwise download the PNG and attach it in X, Messenger or another app. Links require a page accessible to the recipient.</p></dialog>'
            '<script type="application/json" id="board-share-data">'+data+'</script><script>'+script+'</script></body></html>')
