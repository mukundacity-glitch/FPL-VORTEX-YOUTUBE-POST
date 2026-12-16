"""Final transfer desk. Keep scene-07 filenames for existing assembly compatibility."""
from html import escape
from .ownership_attack import CATEGORIES, SCRIPT, _fixtures
from .market_analysis import analysis, card_stats


def rank_board(board):
    result = dict(board)
    result["featured"] = [p for p in board["featured"] if p["feature_group"] not in CATEGORIES]
    result["actions"] = {k: [] for k in CATEGORIES}
    result["rank_only"] = True
    return result


def final_board(market, target):
    # Market categories are candidate lists, not guaranteed recommendations.
    used = set()
    actions, statuses, featured = {}, {}, []
    for group in CATEGORIES:
        rows = market.get("pools", market["actions"]).get(group, [])
        actions[group] = []
        for p in rows:
            if p["id"] in used:
                continue
            used.add(p["id"])
            row = dict(p, feature_group=group)
            actions[group].append(row)
            featured.append(row)
            if len(actions[group]) == 3:
                break
        statuses[group] = market["status"][group] if actions[group] else "NO DISTINCT VERIFIED CANDIDATES"
    return dict(gw=target, actions=actions, action_status=statuses, featured=featured)


def script(board, expert=None, budget=100):
    blocks = [f"Gameweek {board['gw']} transfer decision desk. Here are the market candidates and the Vortex verdicts."]
    anchors = []
    for i, p in enumerate(board["featured"], 1):
        anchor = f"Player {i} is {p['full_name']}"
        anchors.append(anchor)
        body = analysis(p, _fixtures(p, voice=True), budget=budget)
        extra = expert(p) if expert else ""
        # Do not exceed the bounded word budget by injecting an opinion.
        if extra and len((anchor+" "+body+" "+extra).split()) <= budget:
            body += " " + extra
        blocks.append(anchor+". "+body)
    if not anchors:
        blocks.append("There are no distinct verified market candidates. Do not make a transfer based on missing data.")
    return " ".join(blocks), anchors


def validate_cues(board, cues, duration):
    times = [float(x) for x in cues]
    if len(times) != len(board["featured"]) or not 0 < duration <= 570:
        raise ValueError("Transfer desk timing contract failed")
    if any(not 0 < a < b or b-a > 60 for a,b in zip(times,[*times[1:],duration])):
        raise ValueError("Transfer desk player exceeds 60 seconds or cue order is invalid")
    return times


def render(board, cues, duration, visual, header, footer, base_css):
    times = validate_cues(board, cues, duration)
    esc = lambda v: escape(str(v), quote=True)
    def fmt(p, k, spec):
        return format(p[k],spec) if p.get(k) is not None else "—"
    columns = []
    for group in CATEGORIES:
        rows = []
        for p in board["actions"][group]:
            img = visual(p).get("src")
            portrait = f'<img src="{esc(img)}" alt="">' if img else '<span aria-hidden="true"></span>'
            rows.append(f'<div class="row" data-group="{group}" data-player="{p["id"]}">{portrait}'
                        f'<div><strong>{esc(p["name"])}</strong><small>{esc(p["club"])} · £{fmt(p,"price",".1f")}m</small></div>'
                        f'<b>{fmt(p,"xpts",".2f")} xPTS</b><small>{esc(p["signal"])}</small></div>')
        columns.append(f'<section class="column" data-group="{group}"><h2>{group}</h2>'
                       f'<p>{esc(board["action_status"][group])}</p>'+ "".join(rows) + "</section>")
    cards = []
    for p, a, b in zip(board["featured"],times,[*times[1:],duration]):
        asset = visual(p)
        img = f'<img src="{esc(asset["src"])}" alt="">' if asset.get("src") else ""
        badge = f'<img class="badge" src="{esc(asset["badge"])}" alt="">' if asset.get("badge") else ""
        group = p["feature_group"]
        letters = "".join(f'<span style="--delay:{i*.10:.2f}s">{c}</span>' for i,c in enumerate(group))
        fixtures = "".join(f'<span>GW{f["gw"]} {esc(f.get("opponent",""))} ({f["venue"]}) · {fmt(f,"fdr","g")}</span>' for f in p.get("run", []))
        # Shared facts are not represented as guaranteed recommendations.
        verdict = analysis(p, _fixtures(p, voice=True)).split("Verdict:")[-1].strip()
        cards.append(f'<article class="feature" data-group="{group}" data-player="{p["id"]}" data-start="{a}" data-end="{b}">'
                     f'<div class="category">{letters}</div><div class="photo">{img}</div>'
                     f'<div class="detail"><h2>{esc(p["full_name"])}{badge}</h2><p>{esc(p["club"])} · {esc(p["pos"])} · £{fmt(p,"price",".1f")}m</p>'
                     f'<p>{esc(_fixtures(p))} · {fmt(p,"xpts",".2f")} NEXT-GW xPTS</p>'
                     f'{card_stats(p)}<div class="fixtures">{fixtures}</div><p class="verdict">{esc(verdict)}</p></div></article>')
    return ('<!doctype html><html><head><meta charset="utf-8"><title>Transfer decision desk</title><style>'
            +base_css+CSS+'</style></head><body>'+header+
            f'<header class="heading">GW{board["gw"]} • WHO TO BUY, SELL &amp; HOLD</header>'
            '<main><div class="stage"><div class="standby">TRANSFER DECISION DESK</div>'+"".join(cards)+
            '</div><aside>'+"".join(columns)+'</aside></main>'+footer+SCRIPT.replace("el.style.opacity=String(enter*(1-.9*exit));", """el.style.opacity=String(enter*(1-.9*exit));
     [...el.querySelectorAll('.category span')].forEach((letter,i)=>{letter.style.opacity=String(still||reduce?1:.35+.65*ease((t-start-i*.10)/.24));});
     [...el.querySelectorAll('.market-stats div')].forEach((tile,i)=>{tile.style.opacity=String(still||reduce?1:.25+.75*ease((t-start-i*.24)/.42));});""")+
            '<script>document.querySelectorAll(".feature").forEach(e=>{e.style.setProperty("--duration",(Number(e.dataset.end)-Number(e.dataset.start))+"s")})</script></body></html>')


CSS = """
*{box-sizing:border-box}html,body{margin:0;width:3840px;height:2160px;overflow:hidden}
body{background:radial-gradient(ellipse at 70% 0%,#153d50,#071727 60%,#050e1b);color:#eff8ff;font-family:Montserrat,Arial,sans-serif}
.heading{position:absolute;top:202px;left:70px;right:70px;font:900 98px/.95 'Bebas Neue',Impact,sans-serif;border-bottom:3px solid #396779;padding-bottom:20px}
main{position:absolute;top:354px;left:70px;right:70px;bottom:222px;display:grid;grid-template-columns:2fr 1fr;gap:28px}
.stage{position:relative;border:2px solid #315873;border-radius:26px;overflow:visible}
.standby{position:absolute;inset:0;display:grid;place-content:center;color:#7be8ef;font:900 100px 'Bebas Neue',Impact,sans-serif;text-align:center}
[data-group=BUY]{--accent:#6ef0a8}[data-group=SELL]{--accent:#ff8995}[data-group=HOLD]{--accent:#ffdc73}
.feature{position:absolute;inset:0;display:grid;grid-template-columns:38% minmax(0,1fr);grid-template-rows:140px minmax(0,1fr);gap:20px;background:linear-gradient(145deg,#15465b,#071827 70%);border:3px solid var(--accent);border-radius:26px;opacity:0;padding:45px;z-index:5;overflow:hidden;pointer-events:none}
.category{grid-column:1/-1;font:900 125px/.9 'Bebas Neue',Impact,sans-serif;color:var(--accent);letter-spacing:15px;text-align:center}
.category span{display:inline-block}
.category span{opacity:1}
.photo{min-height:0;min-width:0;display:grid;place-items:end center}.photo img{width:100%;height:100%;object-fit:contain;object-position:bottom}
.detail{min-height:0;min-width:0;display:flex;flex-direction:column;gap:12px}
.detail h2{font:900 72px/.95 'Bebas Neue',Impact,sans-serif;overflow-wrap:anywhere;margin:0}
.badge{width:70px;height:70px;object-fit:contain;vertical-align:middle;margin-left:15px}
.detail p{margin:0;font-size:40px;font-weight:700;line-height:1.12}
.market-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.market-stats div{min-width:0;padding:8px;background:#102d42;border-radius:10px;display:grid;gap:5px}
.market-stats small{font-size:25px;color:#a9c8d6}.market-stats b{font-size:40px;color:white}
.fixtures{display:flex;flex-wrap:wrap;gap:8px}.fixtures span{font-size:30px;padding:8px 12px;background:#1b4053;border-radius:6px}
.detail .verdict{color:var(--accent);border-top:2px solid var(--accent);padding-top:12px;font-size:34px}
aside{display:grid;grid-template-rows:repeat(3,minmax(0,1fr));gap:14px;min-height:0}
.column{border:2px solid var(--accent);border-radius:16px;background:#091c30;padding:16px;min-height:0;overflow:hidden}
.column h2{font:900 65px/.95 'Bebas Neue',Impact,sans-serif;color:var(--accent);margin:0}
.column p{font-size:25px;margin:8px 0;color:#d0e5ee}
.row{display:grid;grid-template-columns:68px minmax(0,1fr) 180px 180px;gap:14px;align-items:center;background:#10253c;border:2px solid #28445a;border-radius:10px;padding:8px;height:105px;margin-top:8px}
.row img{width:65px;height:85px;object-fit:contain}.row strong{font:900 42px/.95 'Bebas Neue',Impact,sans-serif;display:block;overflow-wrap:anywhere}.row small{display:block;font-size:25px;color:#bed1dd}.row b{font-size:30px;color:var(--accent)}
.row.active{border-color:var(--accent);background:#194653}.row.parked{box-shadow:inset 5px 0 var(--accent)}
"""


def patch_cells(payload):
    """Replace the existing sixth presentation in place, retaining assembly paths."""
    cells = payload["cells"]
    audio = "".join(cells[4]["source"])
    a = audio.index("# SCENE 7 — DAY 2 SUMMARY + NEXT VIDEO PREVIEW")
    b = audio.index("# Measured narration runtime:", a)
    audio = audio[:a] + '''# SCENE 7 — FINAL TRANSFER DECISION DESK
from day2.final_transfer_desk import final_board as _vx_final_board, script as _vx_final_script, validate_cues as _vx_final_validate
from day2.final_transfer_desk import player_opinion as _vx_final_opinion
_vx_desk = _vx_final_board(_vx_mkt, int(target_gw))
_vx_desk_script, _vx_desk_anchors = _vx_final_script(_vx_desk, expert=lambda p: _vx_final_opinion(int(target_gw), p))
scene7_narration = vx_full_word_narration(_vx_desk_script, context="Final transfer desk")
scene7_audio_path = os.path.join(AUDIO_DIR, "scene_07_ryan.mp3")
if SCENE_SELECTION.get("scene_07_outro", False):
    for _vx_budget in (100, 80, 60):
        _vx_desk_script, _vx_desk_anchors = _vx_final_script(_vx_desk, expert=lambda p: _vx_final_opinion(int(target_gw), p), budget=_vx_budget)
        scene7_narration = vx_full_word_narration(_vx_desk_script, context="Final transfer desk")
        asyncio.run(vx_generate_voiceover(scene7_narration, scene7_audio_path, mood="outro", context="Final transfer desk"))
        scene7_duration = vx_audio_duration(scene7_audio_path, buffer=2.4)
        _vx_desk_cues = [vx_tts_phrase_time(scene7_audio_path, vx_full_word_narration(a, context="Final transfer player")) for a in _vx_desk_anchors]
        try:
            _vx_final_validate(_vx_desk, _vx_desk_cues, scene7_duration)
        except ValueError:
            if _vx_budget == 60:
                raise
        else:
            break
else:
    scene7_duration, _vx_desk_cues = 0.0, []
_vx_desk.update(cues=_vx_desk_cues)
_vx_desk_path = os.path.join(DATA_DIR, "scene_07_outro_data.json")
with open(_vx_desk_path, "w", encoding="utf-8") as _vx_desk_file:
    json.dump(_vx_desk, _vx_desk_file, ensure_ascii=False, indent=2)
SCENE_DATA["scene_07_outro"] = dict(target_gw=int(target_gw), model_version="VORTEX-TRANSFER-DESK-1", transfer_desk=_vx_desk,
    narration=scene7_narration, audio_path=scene7_audio_path, duration=scene7_duration, data_paths=[_vx_desk_path])

''' + audio[b:]
    cells[4]["source"] = audio.splitlines(keepends=True)
    body = '''# SCENE 7 — FINAL TRANSFER DECISION DESK
from pathlib import Path as _vx_final_path
from day2.final_transfer_desk import render as _vx_final_render
if SCENE_SELECTION.get("scene_07_outro", False):
    _vx_final_scene = SCENE_DATA["scene_07_outro"]
    _vx_final_data = _vx_final_scene["transfer_desk"]
    HTML_SLIDE_PATH = os.path.join(EXPORT_DIR, "slide_06_outro.html")
    PNG_FULL = os.path.join(EXPORT_DIR, "slide_06_outro.png")
    vx_replace_output_path(HTML_SLIDE_PATH)
    _vx_final_path(HTML_SLIDE_PATH).write_text(_vx_final_render(
        _vx_final_data, _vx_final_data["cues"], _vx_final_scene["duration"], vx_player_visual,
        vx_page_header_html(target_gw, "DAY 2 • TRANSFER DECISION DESK"),
        vx_page_footer_html(target_gw), VX_PAGE_SETUP_CSS), encoding="utf-8")
    asyncio.run(vx_snapshot_png(HTML_SLIDE_PATH, PNG_FULL, width=PNG_WIDTH, height=PNG_HEIGHT, query="?static=1"))
'''
    cells[17]["source"] = body.splitlines(keepends=True)


def player_opinion(gameweek, player):
    """Only attribute current, identity-matched opinions; no external stats substituted."""
    from .editorial import decisions, _player_ids
    for opinion in decisions(gameweek, [player], limit=2):
        if player["id"] not in _player_ids(opinion.get("players", [])):
            continue
        return f"{opinion['author']} is {str(opinion['decision']).strip().rstrip('.')}."
    return ""
