"""Extend the existing interactive FDR dashboard with the remaining report tabs."""
import base64
import html
import json


def build(source, boards):
    start = '<script type="application/json" id="board-share-data">'
    before, rest = source.split(start, 1)
    original, after = rest.split('</script>', 1)
    data = json.loads(original)
    nav, panels = [], []
    for board in boards:
        slug = board['slug']
        data[slug] = dict(filename=board['filename'], caption=board['post'],
                          png=base64.b64encode(board['image'].read_bytes()).decode('ascii'))
        if board['number'] <= 8:
            continue
        label = html.escape(f"{board['number']}. {board['label']}")
        nav.append(f'<button id="tab-{slug}" role="tab" aria-controls="panel-{slug}" '
                   f'aria-selected="false" tabindex="-1" data-board="{slug}">{label}</button>')
        panels.append(f'<section id="panel-{slug}" role="tabpanel" aria-labelledby="tab-{slug}" hidden>'
                      f'<article class="analytics-report"><h1>{label}</h1>'
                      f'<img data-report-image="{slug}" alt="{html.escape(board["label"])} report">'
                      f'<pre>{html.escape(board["post"])}</pre><p>Character count: {len(board["post"])}</p>'
                      '</article></section>')
    before = before.replace('</nav></div>', ''.join(nav)+'</nav></div>', 1)
    before = before.replace('<dialog id="tooltip">', ''.join(panels)+'<dialog id="tooltip">', 1)
    before = before.replace('<title>FPL VORTEX · FDR dashboard</title>', '<title>FPL VORTEX · Complete analytics</title>')
    before = before.replace('FDR DASHBOARD', 'COMPLETE ANALYTICS')
    for b in boards[:8]:
        # Preserve the actual FDR tab labels and controls, adding stable numbering.
        needle = f'data-board="{b["slug"]}">'
        before = before.replace(needle, needle+f'{b["number"]}. ', 1)
    css = ('.analytics-report{max-width:1100px;margin:24px auto;padding:20px;color:#f3f8ff}'
           '.analytics-report img{display:block;max-width:100%;height:auto;margin:auto;max-height:85vh;object-fit:contain}'
           '.analytics-report pre{white-space:pre-wrap;font:inherit;line-height:1.6;text-transform:none}'
           '.analytics-report p{text-transform:none}'
           '.dashboard-tabs{flex-wrap:wrap}.analytics-report h1{font-size:1.4rem}')
    before = before.replace('</style>', css+'</style>', 1)
    # One embedded PNG per report. The gallery loads from the same sharing payload.
    script = ('const reports=JSON.parse(document.querySelector("#board-share-data").textContent);'
              'document.querySelectorAll("[data-report-image]").forEach(img=>{'
              'const key=img.dataset.reportImage;'
              'img.src="data:image/png;base64,"+reports[key].png;});')
    payload = json.dumps(data, ensure_ascii=True, separators=(',', ':')).replace('<', '\\u003c')
    return before+start+payload+'</script>'+after.replace('</body>', '<script>'+script+'</script></body>', 1)
