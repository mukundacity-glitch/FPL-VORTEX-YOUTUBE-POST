"""Day 2's first analysis slide. Actual FPL returns and existing V3 estimates stay separate."""
from concurrent.futures import ThreadPoolExecutor
from html import escape
from math import isfinite

POSITIONS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
FLAGS = {"d": ("DOUBT", "#ffd05c"), "i": ("INJ", "#ff7882"),
         "s": ("SUSP", "#ff7882"), "u": ("OUT", "#ff7882"), "n": ("OUT", "#ff7882")}


def _integer(value):
    return value if type(value) is int and value >= 0 else None


def _estimate(value, limit=None):
    return (float(value) if type(value) in (int, float) and isfinite(value)
            and value >= 0 and (limit is None or value <= limit) else None)


def completed(bootstrap):
    """Use verified official scoring locks, never the current provisional round."""
    settled = sorted(e["id"] for e in bootstrap["events"]
                     if type(e.get("id")) is int and e["id"] > 0
                     and e.get("finished") is True and e.get("data_checked") is True)
    if settled and settled != list(range(1, settled[-1] + 1)):
        raise ValueError("Day 2 DEFCON has an incomplete official gameweek sequence")
    return settled


def _weekly(document):
    if not isinstance(document, dict) or not isinstance(document.get("elements"), list) or not document["elements"]:
        raise ValueError("Day 2 DEFCON official weekly totals are missing")
    packed = {}
    for row in document["elements"]:
        if type(row.get("id")) is not int or row["id"] in packed:
            raise ValueError("Day 2 DEFCON player IDs are invalid or duplicated")
        stats = row.get("stats") or {}
        values = tuple(_integer(stats.get(key)) for key in ("defensive_contribution", "minutes", "starts"))
        if None in values:
            # Never treat a missing statistic as a played zero.
            continue
        packed[row["id"]] = values
    if not packed:
        raise ValueError("Day 2 DEFCON weekly values have no compatible official data")
    return packed


def _has_result(fixture):
    return ((fixture.get("finished") is True or fixture.get("finished_provisional") is True)
            and _integer(fixture.get("team_h_score")) is not None
            and _integer(fixture.get("team_a_score")) is not None)


def board(bootstrap, forecasts, next_gw, *, fetch, fixtures=()):
    weeks = completed(bootstrap)
    candidate = (weeks[-1] if weeks else 0) + 1
    matches = [row for row in fixtures if row.get("event") == candidate]
    results = [row for row in matches if _has_result(row)]
    provisional = (candidate < int(next_gw) and bool(results)
                   and any(e.get("id") == candidate for e in bootstrap["events"]))
    if provisional:
        weeks.append(candidate)
    n = weeks[-1] if weeks else 0
    meta = dict(provisional=provisional, coverage=(len(results), len(matches)) if provisional else None)
    observed_teams = {f.get(k) for f in results for k in ("team_h", "team_a")} - {None}
    pending_teams = {f.get(k) for f in matches if not _has_result(f) for k in ("team_h", "team_a")} - {None}
    complete_teams = observed_teams - pending_teams
    header = [f"GW1–GW{n-2}" if n > 2 else "—", f"GW{n-1}" if n > 1 else "—", f"GW{n}" if n else "—"]
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            actual = list(pool.map(lambda week: _weekly(fetch(week)), weeks))
    except (OSError, ValueError) as error:
        print(f"[DAY 2] DEFCON official totals unavailable ({type(error).__name__})")
        return dict(n=n, target=int(next_gw), headers=header, rows=[], **meta)
    rows = []
    for p in bootstrap["elements"]:
        pid, pos = p.get("id"), POSITIONS.get(p.get("element_type"))
        name, cost = p.get("web_name"), _integer(p.get("now_cost"))
        if type(pid) is not int or pos not in ("DEF", "MID", "FWD") or not name or cost is None:
            continue
        records = [week.get(pid) for week in actual]
        observed = [r for r in records if r is not None]
        # The public per-GW archive may predate the player's registration.
        # Such weeks have no historical DC and no start; recent missing values stay unknown.
        minutes = sum(r[1] for r in observed)
        actions = sum(r[0] for r in observed)
        if not minutes or not actions:
            continue
        past = [r for r in records[:-2] if r is not None]
        dc_past, min_past = sum(r[0] for r in past), sum(r[1] for r in past)
        f = forecasts.get(pid)
        chance = _estimate(p.get("chance_of_playing_next_round"), 100)
        latest = records[-1] if records else None
        if provisional and latest == (0, 0, 0) and p.get("team") not in observed_teams:
            latest = None  # Do not display a pending fixture as a confirmed zero.
        minutes_window = records
        # A pending match (also the second leg of a double) is not a zero-minute outing.
        if provisional and (p.get("team") not in complete_teams or latest is None):
            minutes_window = records[:-1]
        usage = [r for r in minutes_window if r is not None]
        sample_weeks = len(minutes_window)
        rows.append(dict(id=pid, name=name, full_name=" ".join(str(p.get(k) or "") for k in ("first_name","second_name")).strip() or name,
                         pos=pos, price=cost / 10, status=p.get("status"), official_chance=chance,
                         average=90 * dc_past / min_past if min_past else None,
                         previous=records[-2][0] if n >= 2 and records[-2] else None,
                         latest=latest[0] if latest is not None else None,
                         minutes=sum(r[1] for r in usage) / sample_weeks if sample_weeks else None,
                         starts=sum(r[2] > 0 for r in usage), minutes_weeks=sample_weeks,
                         total_actions=actions, rate=90 * actions / minutes,
                         xmins=_estimate(getattr(f, "next_minutes", None)),
                         start_probability=_estimate(getattr(f, "start_probability", None), 1)))
    # Rank by sustained official actions, so a one-minute cameo cannot top the board.
    # The displayed historical DC/90 is still an unadjusted rate over its own window.
    rows.sort(key=lambda row: (-row["total_actions"], -row["rate"], -(row["minutes"] if row["minutes"] is not None else -1), row["id"]))
    return dict(n=n, target=int(next_gw), headers=header, **meta,
                rows=[dict(row, rank=i) for i, row in enumerate(rows[:20], 1)] if len(rows) >= 20 else [])


def narration(packet):
    n = packet["n"]
    if not packet["rows"]:
        return ("Defensive contributions and expected minutes. There is not enough settled official data to rank players yet.", [])
    start = (f"Defensive contributions and expected minutes. This table ranks players by total defensive actions "
             f"through Gameweek {n}. The last two columns of defensive data show actual counts, not point forecasts.")
    if packet.get("provisional"):
        played, scheduled = packet["coverage"]
        start += (f" Gameweek {n} is provisional, with {played} of {scheduled} fixtures at full time. "
                  "The ranking includes official results so far. Minutes and starts exclude the provisional round for clubs still waiting to finish.")
    segments, anchors = [start], []
    for row in packet["rows"][:3]:
        anchor = f"Number {('one','two','three')[row['rank']-1]} is {row['full_name']}"
        baseline = ("The earlier average is not available yet." if row["average"] is None else
                    f"The earlier average was {row['average']:.1f} defensive actions per ninety minutes.")
        xmins = row["xmins"]
        projection = (f"The model expects {xmins:.0f} minutes next Gameweek." if xmins is not None
                      else "The model has no verified minutes estimate for this player.")
        flag = row["status"]
        if row["official_chance"] is not None:
            status = f"Fantasy Premier League lists a {row['official_chance']:.0f} percent chance of playing."
        elif flag in FLAGS:
            status = "Fantasy Premier League has flagged this player without giving a probability."
        elif row["start_probability"] is not None:
            status = f"The model gives a {row['start_probability']:.0%} chance of starting."
        else:
            status = "There is no verified probability of playing."
        segments.append(f"{anchor}. {baseline} {projection} {status}")
        anchors.append(anchor)
    return " ".join(segments), anchors


def _display(value, spec=""):
    return format(value, spec) if value is not None else "—"


def render(packet, cues, duration, visual, fonts=""):
    """4K, two fixed six-column grids; the shared renderer owns capture and audio."""
    e = lambda x: escape(str(x), quote=True)
    cuts = {i + 1: (t, cues[i + 1] if i + 1 < len(cues) else min(duration, t + 18))
            for i, t in enumerate(cues)}
    heads = 'PLAYER IDENTITY', *packet["headers"], 'MIN', 'START'
    header = "".join(f"<b>{e(h)}" + ("<small>DC/90</small>" if i == 1 else
                     '<small style="color:#ffd05c">PROVISIONAL</small>' if i == 3 and packet.get("provisional")
                     else "") + "</b>" for i, h in enumerate(heads))

    def player(r):
        fields = [_display(r["average"], ".1f"), _display(r["previous"]), _display(r["latest"]),
                  f'{r["minutes"]:.0f}′' if r["minutes"] is not None else "—",
                  f'{r["starts"]}/{r["minutes_weeks"]}' if r["minutes_weeks"] else "—"]
        status, color = FLAGS.get(r["status"], ("", ""))
        badge = (f'<strong class="flag" style="--flag:{color}">{status}</strong>' if status else "")
        source = visual(r).get("src")
        photo = f'<img src="{e(source)}" alt="">' if source else '<span class="photo"></span>'
        delay, end = cuts.get(r["rank"], (0, 0))
        focus = f' focus" style="--at:{delay:.3f}s;--span:{end-delay:.3f}s' if end > delay else ''
        return (f'<div class="row{focus}" data-rank="{r["rank"]}"><div class="player">'
                f'<span class="rank">{r["rank"]:02}</span>{photo}<div class="bio">'
                f'<b class="name">{e(r["name"])}</b><small>${r["price"]:.1f}M|{r["pos"]}</small></div>{badge}</div>'
                + ''.join(f'<span class="stat">{e(f)}</span>' for f in fields) + '</div>')

    groups = ''.join(f'<section><div class="gridhead">{header}</div>'
                     + ''.join(player(r) for r in packet["rows"][a:a + 10]) + '</section>'
                     for a in (0, 10))
    none = '<aside>AWAITING SETTLED OFFICIAL DATA</aside>' if not packet["rows"] else ''
    css = """
    *{box-sizing:border-box}html,body{margin:0;width:3840px;height:2160px;overflow:hidden}
    body{font:600 49px "Day2 Shared Inter",Arial,sans-serif;color:#ecf5f7;background:radial-gradient(ellipse at 90% 0%,#154450,#071724 65%,#08101b);padding:78px 118px;font-variant-numeric:tabular-nums}
    header{display:flex;justify-content:space-between;align-items:end;border-bottom:3px solid #477783;padding-bottom:30px;margin-bottom:34px}
    h1{font:100px/1 "Day2 Shared Bebas Neue","Arial Narrow",sans-serif;letter-spacing:4px;margin:12px 0 0}
    .eyebrow,.source{color:#94e8e3;letter-spacing:4px;font-size:35px}.round{color:#ffda8e;font-size:50px}
    main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:48px}
    section{border-radius:32px;border:2px solid #32545f;overflow:hidden;background:#0c2030;min-width:0}
    .gridhead,.row{display:grid;grid-template-columns:minmax(0,3.3fr) repeat(5,minmax(0,1fr));align-items:center;text-align:center;padding:0 20px}
    .gridhead{height:116px;background:#153449;color:#bcefed;font-size:39px}
    .gridhead>b:first-child{text-align:left;padding-left:28px}small{display:block;font-size:33px;white-space:nowrap}
    .gridhead small{color:#9fb9cb;font-size:28px;margin-top:4px}
    .row{height:149px;border-top:2px solid #25404f;position:relative}
    .row:nth-child(2n){--row-bg:#102838}.row:nth-child(2n+1){--row-bg:#0b202e}.row{background:var(--row-bg)}
    .player{display:flex;align-items:center;text-align:left;gap:14px;min-width:0;padding-right:20px}
    .rank{color:#81c7c8;width:64px;flex:none;font:600 41px "Day2 Shared Barlow Condensed",Arial}
    img,.photo{width:102px;height:108px;object-fit:contain;flex:none}
    .bio{min-width:0;flex:1}.name{display:block;white-space:nowrap;font-size:46px;line-height:1.12}
    .bio small{color:#aacad1;margin-top:6px}.flag{padding:7px 9px;background:var(--flag);color:#141820;font-size:29px;border-radius:5px;flex:none}
    .stat{font:600 57px "Day2 Shared Barlow Condensed",Arial;color:#eef8ff;white-space:nowrap}
    footer{margin-top:29px;color:#adc9d1;font-size:32px;display:flex;justify-content:space-between}
    aside{position:absolute;left:1250px;top:850px;color:#ffd88c}
    .focus{animation:defcon-focus var(--span) linear var(--at) both}
    @keyframes defcon-focus{0%,100%{box-shadow:inset 0 0 0 0 #50f3d3;background:var(--row-bg)}
      2%,97%{box-shadow:inset 0 0 0 5px #50f3d3;background:#1c4651}}
    html.vx-video:not(.vx-run) .focus{animation-play-state:paused}
    html:not(.vx-video) .focus{animation:none}
    """
    fit = """<script>document.fonts.ready.then(()=>{for(const el of document.querySelectorAll('.name')){
      let size=46;while(el.scrollWidth>el.clientWidth&&size>20){size-=1;el.style.fontSize=size+'px';}
    }});</script>"""
    coverage = ""
    if packet.get("provisional"):
        played, scheduled = packet["coverage"]
        coverage = f' · GW{packet["n"]} provisional ({played}/{scheduled} at full time)'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>DEFCON Players</title>'
            f'<style>{fonts}{css}</style></head><body><header><div><div class="eyebrow">FPL VORTEX / DAY 2</div>'
            '<h1>DEFCON PLAYERS &amp; EXPECTED MINUTES</h1></div>'
            f'<div class="round">GW{packet["target"]} PREVIEW</div></header><main>{groups}</main>{none}'
            f'<footer><span>Ranked by total defensive actions · Starts count gameweeks with a start{coverage}</span>'
            '<span class="source">OFFICIAL FPL / VORTEX V3</span></footer>'
            f'{fit}</body></html>')


def verify(packet, cues, duration):
    rows = packet["rows"]
    if rows and len(rows) != 20:
        raise ValueError("Day 2 DEFCON has fewer than 20 measured players")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate DEFCON player")
    if [r["rank"] for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("Non-consecutive DEFCON rankings")
    if len(cues) != min(3, len(rows)) or not all(0 < a < b for a, b in zip(cues, [*cues[1:], duration])):
        raise ValueError("Day 2 DEFCON exact narration cues are missing or unordered")
    if not 8 <= duration <= 100:
        raise ValueError("Day 2 DEFCON narration duration is outside its local contract")


def patch_cells(payload):
    """Patch only the first analysis scene, first agenda entry, and their local audit."""
    cells = payload["cells"]

    def source(i):
        return "".join(cells[i]["source"])

    def replace(text, before, after):
        if text.count(before) != 1:
            raise ValueError("Day 2 DEFCON pinned anchor drift: " + before[:55])
        return text.replace(before, after, 1)

    title = "DEFCON PLAYERS & EXPECTED MINUTES"
    audio = replace(source(4),
                    '"title": "EXPECTED MINUTES",\n        "desc": "STARTING SECURITY • 4-PLAYER COMPARISON",\n        "trigger_phrase": "expected minutes",',
                    f'"title": "{title}",\n        "desc": "TOP 20 • DEFCON AND STARTS",\n        "trigger_phrase": "defensive contributions and expected minutes",')
    audio = replace(audio, ": expected minutes, ownership pressure, rank upside,",
                    ": defensive contributions and expected minutes, ownership pressure, rank upside,")
    start = audio.index("scene2_narration = vx_full_word_narration(")
    end = audio.index("_s2_data_updated = ", start)
    audio = audio[:start] + '''from day2.defcon_slide import board as _vx_def_board, narration as _vx_def_speech, verify as _vx_def_verify
from day2.shared import get_json as _vx_def_get
if SCENE_SELECTION.get("scene_02_expected_minutes", False):
    _vx_def_data = _vx_def_board(_day2_frozen("bootstrap"), _vx_day2_math.players,
        int(target_gw), fixtures=_day2_frozen("fixtures"), fetch=lambda gw: _vx_def_get(f"https://fantasy.premierleague.com/api/event/{gw}/live/"))
    scene2_narration, _vx_def_anchors = _vx_def_speech(_vx_def_data)
    scene2_audio_path = os.path.join(AUDIO_DIR, "scene_02_ryan.mp3")
    asyncio.run(vx_generate_voiceover(scene2_narration, scene2_audio_path, mood="analysis", context="Scene 2 DEFCON players"))
    scene2_duration = vx_audio_duration(scene2_audio_path, buffer=2.2)
    _vx_def_cues = [vx_tts_phrase_time(scene2_audio_path, phrase) for phrase in _vx_def_anchors]
    _vx_def_verify(_vx_def_data, _vx_def_cues, scene2_duration)
else:
    _vx_def_data, _vx_def_cues = None, []
    scene2_narration, scene2_audio_path, scene2_duration = "", "", 0.0
SCENE2_MIN_SECONDS, SCENE2_MAX_SECONDS = 8.0, 100.0

''' + audio[end:]
    marker = 'print("✅ Scene 2 ranked display:"'
    audio = replace(audio, marker,
                    'SCENE_DATA["scene_02_expected_minutes"].update(defcon_board=_vx_def_data, defcon_cues=_vx_def_cues)\n\n' + marker)
    agenda = replace(source(5), '    "EXPECTED MINUTES",', f'    "{title}",')
    # Scope fit to the longer first title; do not change other agenda rows.
    agenda = replace(agenda, '  .currentGroup .agenda-title {{ font-size:60px!important; }}',
                     '  .currentGroup .agenda-title {{ font-size:60px!important; }}\n'
                     '  .currentGroup .agenda-01 .agenda-title {{ font-size:47px!important; }}')
    presentation = '''# CELL 6: SCENE 2 — DEFCON PLAYERS & EXPECTED MINUTES
from day2.defcon_slide import render as _vx_def_render, verify as _vx_def_visual_verify
from day2.shared import font_faces as _vx_def_fonts
from pathlib import Path as _vx_def_Path
if SCENE_SELECTION.get("scene_02_expected_minutes", False):
    _vx_def_scene = SCENE_DATA["scene_02_expected_minutes"]
    _vx_def_visual_verify(_vx_def_scene["defcon_board"], _vx_def_scene["defcon_cues"], _vx_def_scene["duration"])
    HTML_SLIDE_PATH = os.path.join(SLIDE_DIR, "slide_01_expected_minutes.html")
    STATIC_PNG = os.path.join(SLIDE_DIR, "slide_01_expected_minutes.png")
    vx_replace_output_path(HTML_SLIDE_PATH)
    _vx_def_Path(HTML_SLIDE_PATH).write_text(_vx_def_render(
        _vx_def_scene["defcon_board"], _vx_def_scene["defcon_cues"], _vx_def_scene["duration"],
        vx_player_visual, _vx_def_fonts(_vx_def_Path(os.environ["DAY2_SHARED_ROOT"]))), encoding="utf-8")
    asyncio.run(vx_snapshot_png(
        HTML_SLIDE_PATH, STATIC_PNG, width=PNG_WIDTH, height=PNG_HEIGHT, query="?static=1"
    ))
'''
    audit = replace(source(19), 'for _idx in (5, 7, 9, 11, 13, 15, 17):',
                    'for _idx in (5, 9, 11, 13, 15, 17):')
    start = audit.index("# 11) Scene 2 enlarged typography")
    end = audit.index("# 12) Scene 5", start)
    audit = audit[:start] + '''# 11) Scoped Scene 2 replacement retains the verified canvas and narration path.
_scene2_src = "".join(_cells[7].get("source", []))
for _token in ("_vx_def_render(", "_vx_def_visual_verify(", "vx_player_visual", "_vx_def_fonts("):
    if _scene2_src.count(_token) != 1:
        raise RuntimeError(f"Final audit failed: DEFCON slide contract missing {_token!r}")

''' + audit[end:]
    audit = replace(audit, "Scene 2 enlarged xMins/xPts/Start/FDR labels and fitted FDR values verified",
                    "Scene 2 DEFCON canvas, approved fonts, photos and exact row cues verified")
    for i, text in ((4, audio), (5, agenda), (7, presentation), (19, audit)):
        cells[i]["source"] = text.splitlines(keepends=True)
