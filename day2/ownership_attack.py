"""Only Day 2 Ownership Pressure: strict differential selection and next-GW market board."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape
from math import isfinite
from zoneinfo import ZoneInfo

from vortex.day1_price_watch import _clock, _row


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if isfinite(value) else None


def _week(data):
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list) or not data["elements"]:
        raise ValueError("Missing official weekly minutes")
    result = {}
    for entry in data["elements"]:
        pid, stats = entry["id"], entry["stats"]
        if type(pid) is not int or pid in result:
            raise ValueError("Invalid weekly player identity")
        result[pid] = tuple(stats.get(k) for k in ("minutes", "starts", "defensive_contribution"))
    return result


def select(rows, *, safe_eo, eo_by_id, protected_ids, events, target, fetch):
    if not safe_eo or not eo_by_id:
        return [], "VERIFIED TOP 1K EO UNAVAILABLE"
    in_range = []
    for row in rows:
        pid = row["id"]
        eo = _number(eo_by_id.get(pid, {}).get("eo_top_1k"))
        start = _number(row.get("start_probability"))
        fdr = _number(row.get("fixture_fdr"))
        points = _number(row.get("expected_points"))
        if (pid not in protected_ids and eo is not None and 5 <= eo <= 7
                and start is not None and 80 <= start <= 100
                and str(row.get("availability_status")).upper() == "A"
                and row.get("availability_pct") == 100
                and fdr is not None and 1 <= fdr <= 5 and points is not None and points > 0):
            in_range.append((row, eo, fdr, points))
    if not in_range:
        return [], "NO QUALIFIERS · EXACT EO + AVAILABILITY"

    weeks = sorted(e["id"] for e in events if type(e.get("id")) is int and 0 < e["id"] < target
                   and e.get("finished") is True and e.get("data_checked") is True)
    if not weeks or weeks != list(range(1, weeks[-1] + 1)):
        return [], "COMPLETED-GAMEWEEK HISTORY UNAVAILABLE"
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            history = list(pool.map(lambda gw: _week(fetch(gw)), weeks))
    except (OSError, ValueError, KeyError, TypeError):
        return [], "OFFICIAL MINUTES OR STARTS UNAVAILABLE"

    ranked = []
    for row, eo, fdr, points in in_range:
        records = [week.get(row["id"]) for week in history]
        valid = [(0, 0, 0) if entry is None else entry for entry in records]
        if any(type(m) is not int or m < 0 or type(s) is not int or s < 0 for m, s, _ in valid):
            continue
        total = sum(m for m, _, _ in valid)
        starts = [s > 0 for _, s, _ in valid]
        # A blank or a week before a player's arrival counts zero; a double does
        # not grant two starts toward the gameweek-based qualification threshold.
        if total < 75 * len(weeks) or 100 * sum(starts) < 85 * len(weeks):
            continue
        recent = starts[-5:]
        if 5 * sum(recent) < 4 * len(recent):
            continue
        dc = [d for _, _, d in valid]
        defense = 90 * sum(dc) / total if all(type(d) is int and d >= 0 for d in dc) else None
        attack = sum(_number(row.get(k)) or 0.0 for k in ("projected_xg", "projected_xa"))
        edge = points * (1 - eo / 100)
        ranked.append(dict(row, exposure=eo, ownership_edge=None,
                           fixture_fdr=fdr, historical_avg_minutes=total / len(weeks),
                           historical_starts=sum(starts), completed_weeks=len(weeks),
                           defense_per90=defense, attack_xgi=attack, differential_edge=edge,
                           classification="RANK ATTACK"))
    # V3 xPts already prices fixture, starts, attacking and defensive returns.
    # Within comparable half-point leverage bands, prefer easier canonical FDR,
    # then the established attacking forecast and observed defensive workload.
    ranked.sort(key=lambda r: (-int(r["differential_edge"] * 2 + 1e-9), r["fixture_fdr"],
                               -r["attack_xgi"], -(r["defense_per90"] or 0),
                               -r["differential_edge"], -r["historical_avg_minutes"], r["id"]))
    return ranked[:10], "TOP 1K EO · 5–7% · 75+ MIN"


def spoken(rows, status):
    if not rows:
        sentence = ("Verified Top one thousand effective ownership is unavailable for this gameweek."
                    if status.startswith("VERIFIED") else
                    "No players can be verified against all the effective ownership and minutes rules.")
        return sentence + (" So there is no attack recommendation this week. Overall ownership "
                           "does not include captaincy, and it is not a substitute for effective ownership. "), []
    sentences, triggers = [], []
    for rank, row in enumerate(rows[:5], 1):
        anchor = f"Attack pick {('one', 'two', 'three', 'four', 'five')[rank - 1]} is {row['full_name']}"
        why = (f"{row['exposure']:.2f} percent effective ownership, "
               f"{row['historical_avg_minutes']:.0f} minutes per completed gameweek, "
               f"and {row['historical_starts']} starts across {row['completed_weeks']} gameweeks. "
               f"The fixture rating is {row['fixture_fdr']:g} out of five, "
               f"with {row['expected_points']:.2f} projected points.")
        defense = row["defense_per90"]
        why += f" The model projects {row['attack_xgi']:.2f} expected goal involvements."
        if row.get("pos") in {"DEF", "MID"} and defense is not None:
            why += f" He averages {defense:.1f} defensive actions per ninety minutes."
        sentences.append(f"{anchor}. {why}")
        triggers.append(anchor)
    return " ".join(sentences) + " ", triggers


def patch_cells(payload):
    """Keep the incumbent analytical tables and left panel untouched."""
    cells = payload["cells"]

    def source(i):
        return "".join(cells[i]["source"])

    def one(s, old, new):
        if s.count(old) != 1:
            raise ValueError("Day 2 Ownership Pressure anchor drift: " + old[:55])
        return s.replace(old, new, 1)

    a = source(4)
    a = one(a, '_s3_a1, _s3_a2, _s3_a3, _s3_a4, _s3_a5 = _s3_narrated_low[:5]', '''from day2.ownership_attack import select as _vx_attack_select, spoken as _vx_attack_spoken
from day2.shared import get_json as _vx_attack_fetch
_vx_attack_rows, _vx_attack_status = _vx_attack_select(
    _s3_rows, safe_eo=_s3_day1_eo_safe, eo_by_id=_s3_day1_eo_by_id,
    protected_ids=_s3_high_ids, events=events, target=int(target_gw),
    fetch=lambda gw: _vx_attack_fetch(f"{API_BASE}/event/{gw}/live/"),
)
_vx_attack_speech, _vx_attack_phrases = _vx_attack_spoken(_vx_attack_rows, _vx_attack_status)
_vx_attack_narrated = _vx_attack_rows[:5]
print("[DAY 2] Ownership Pressure right-side selection:", _vx_attack_status,
      [(r["name"], r["exposure"], r["historical_avg_minutes"], r["fixture_fdr"]) for r in _vx_attack_rows])''')
    start = a.index("_s3_attack1_tradeoff = ")
    end = a.index("scene3_narration =", start)
    a = a[:start] + a[end:]
    start = a.index('    + f"On the attack side,')
    end = a.index('    + "Start with projected points,', start)
    a = a[:start] + '    + _vx_attack_speech\n\n' + a[end:]
    a = one(a, "SCENE3_MIN_SECONDS = 60.0",
            "SCENE3_MIN_SECONDS = 60.0 if len(_vx_attack_narrated) == 5 else 20.0")
    start = a.index("_s3_attack_trigger_phrases = [")
    end = a.index("for _item, _phrase in zip(_s3_narrated_high", start)
    a = a[:start] + '''_s3_attack_trigger_phrases = [
    vx_full_word_narration(p, context="Scene 3 verified attack")
    for p in _vx_attack_phrases
]

''' + a[end:]
    a = one(a, 'zip(_s3_narrated_low, _s3_attack_trigger_phrases)',
            'zip(_vx_attack_narrated, _s3_attack_trigger_phrases)')
    a = one(a, 'for r in (_s3_narrated_high + _s3_narrated_low)\n]',
            'for r in (_s3_narrated_high + _vx_attack_narrated)\n]')
    a = one(a, 'for row in (_s3_narrated_high + _s3_narrated_low)\n}',
            'for row in (_s3_narrated_high + _vx_attack_narrated)\n}')
    a = one(a, '    "display_low_7": _s3_display_low,',
            '    "display_low_7": _s3_display_low,\n    "verified_attack_rows": _vx_attack_rows,\n    "verified_attack_status": _vx_attack_status,')
    a = one(a, '(_s3_display_high + _s3_display_low)],',
            '(_s3_display_high + _vx_attack_rows)],')
    a = one(a, '(_s3_narrated_high + _s3_narrated_low)],',
            '(_s3_narrated_high + _vx_attack_narrated)],')

    b = source(9)
    b = one(b, '_s3_low = list(_s3.get("display_low_7") or list(_s3.get("low_players") or [])[:7])',
            '_s3_low = list(_s3["verified_attack_rows"])\n_attack_status = _s3["verified_attack_status"]\n'
            '_s3_visible_count = 7 + len(_s3_low)\n_s3_attack_spoken_count = min(5, len(_s3_low))')
    b = one(b, 'len(_s3_low) != 7', 'not 0 <= len(_s3_low) <= 7')
    b = one(b, 'exactly 7 + 7 visible players', 'seven protect rows and at most seven attack rows')
    b = one(b, 'len(set(_high_ids + _low_ids)) != 14',
            'len(set(_high_ids + _low_ids)) != _s3_visible_count')
    b = one(b, 'expected 14 unique visible player IDs', 'expected unique visible player IDs')
    i = b.index('        impact_label = "ΔXPTS"')
    j = b.index('\n    edge_html', i)
    b = b[:i] + '''        impact_label = "UPCOMING VORTEX FDR"
        impact_value = f"{p['fixture_fdr']:g}/5"
        compare = f"{p['historical_avg_minutes']:.0f} AVG MIN • {p['historical_starts']}/{p['completed_weeks']} GW STARTS"
''' + b[j:]
    b = one(b, '_s3e(_exposure_metric_label)}', "_s3e(_exposure_metric_label if protect else 'TOP 1K EO')}")
    b = one(b, '{exposure:.1f}%', "{exposure:.{1 if protect else 2}f}%")
    b = one(b, 'LOW EXPOSURE + XMINS / XPTS PASS', '{_s3e(_attack_status)}')
    b = one(b, 'ATTACK VALUE = XPTS × (1 − FIELD EXPOSURE) × MINUTES SECURITY',
            'ATTACK: XPTS × (1 − EO), THEN UPCOMING FDR WITHIN POINTS BANDS')
    b = one(b, '7 + 7 VISIBLE • TOP 5 EACH SIDE EXPLAINED',
            '7 + {len(_s3_low)} VISIBLE • TOP PICKS EXPLAINED')
    b = one(b, '_disk.count(\'class="pressureRow\') != 14',
            '_disk.count(\'class="pressureRow\') != _s3_visible_count')
    b = one(b, 'expected 14 visible player rows.', 'visible player count does not match selection.')
    b = one(b, 'TOP 5 EACH SIDE EXPLAINED', 'TOP PICKS EXPLAINED')
    b = one(b, 'len(_rendered_ids) != 14 or len(set(_rendered_ids)) != 14',
            'len(_rendered_ids) != _s3_visible_count or len(set(_rendered_ids)) != _s3_visible_count')
    b = one(b, "'class=\"pressureRow attack narrated\"') != 5",
            "'class=\"pressureRow attack narrated\"') != _s3_attack_spoken_count")
    b = one(b, 'expected top five narrated rows on each side.', 'narrated rows do not match selection.')
    b = one(b, "_disk.count('--focus-for:') != 10",
            "_disk.count('--focus-for:') != 5 + _s3_attack_spoken_count")
    b = one(b, 'expected ten Ryan-derived focus durations.', 'Ryan-derived focus count does not match selection.')
    b = one(b, 'print("✅ Dynamic-data audit: 14 unique visible players • 7 protect + 7 attack • top 5 each side narrated")',
            'print(f"✅ Dynamic-data audit: {_s3_visible_count} unique player rows with verified right-side selection")')
    for i, s in ((4, a), (9, b)):
        cells[i]["source"] = s.splitlines(keepends=True)

LONDON = ZoneInfo("Europe/London")
BOARD_MAX = 10
FEATURED = 3
CATEGORIES = ("BUY", "SELL", "HOLD")
LABELS = {"BUY": "MOST TRANSFERRED IN", "SELL": "MOST TRANSFERRED OUT",
          "HOLD": "PRICE-DROP WATCH • NOT A HOLD RECOMMENDATION"}


def _stamp(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def build_market(bootstrap, fixtures, projections, target, *, now):
    """Separate market facts from recommendations; use existing player forecasts unchanged."""
    actions = {key: [] for key in CATEGORIES}
    status = {key: "CURRENT GAMEWEEK DATA UNAVAILABLE" for key in CATEGORIES}
    teams = {t["id"]: t for t in bootstrap.get("teams", []) if type(t.get("id")) is int}
    elements = bootstrap.get("elements", [])
    players = {p["id"]: p for p in elements if type(p.get("id")) is int and p["id"] > 0
               and p.get("web_name")}
    if len(players) != len(elements) or not players:
        return dict(actions=actions, status=status, directory={})
    target_rows = [f for f in fixtures if f.get("event") == target]
    target_rows.sort(key=lambda f: (f.get("kickoff_time") or "9999", f.get("id", 0)))
    matches, short_matches = {}, {}
    for f in target_rows:
        for side, other, venue in (("h", "a", "home"), ("a", "h", "away")):
            club, opponent = f.get("team_" + side), teams.get(f.get("team_" + other), {})
            if club in teams and opponent.get("name"):
                matches.setdefault(club, []).append((opponent["name"], venue))
                short_matches.setdefault(club, []).append((opponent.get("short_name") or opponent["name"], venue))

    directory = {}
    for pid, p in players.items():
        team = teams.get(p.get("team"), {})
        games = matches.get(p.get("team"), [])
        forecast = projections.get(pid)
        xpts = (_number(forecast.total(1)) if forecast is not None
                and forecast.next_fixture_count == len(games) else None)
        directory[pid] = dict(id=pid, name=p["web_name"],
                              full_name=" ".join(str(p.get(k) or "") for k in ("first_name", "second_name")).strip() or p["web_name"],
                              club=team.get("short_name") or "—", club_id=p.get("team"),
                              fixtures=games, short_fixtures=short_matches.get(p.get("team"), games), xpts=xpts if xpts is not None and xpts >= 0 else None,
                              price=p["now_cost"] / 10 if type(p.get("now_cost")) is int else None,
                              code=p.get("code"), team_code=team.get("code"), pos={1:"GK",2:"DEF",3:"MID",4:"FWD"}.get(p.get("element_type"), "—"))
    nxt = [e for e in bootstrap.get("events", []) if e.get("is_next") is True]
    deadline = _stamp(nxt[0].get("deadline_time")) if len(nxt) == 1 else None
    if (len(nxt) != 1 or nxt[0].get("id") != target or deadline is None
            or deadline.utcoffset() is None or deadline <= now):
        return dict(actions=actions, status=status, directory=directory)

    for key, field in (("BUY", "transfers_in_event"), ("SELL", "transfers_out_event")):
        values = [(pid, p.get(field)) for pid, p in players.items()]
        if not all(type(count) is int and count >= 0 for _, count in values):
            status[key] = "OFFICIAL TRANSFER COUNTS UNAVAILABLE"
            continue
        leaderboard = sorted(((pid, n) for pid, n in values if n > 0), key=lambda p: (-p[1], p[0]))
        actions[key] = [dict(directory[pid], signal=f"{count:,}") for pid, count in leaderboard[:3]]
        status[key] = LABELS[key] if actions[key] else "NO RECORDED TRANSFERS"

    clock, _, fresh = _clock(bootstrap, now)
    tomorrow = now.astimezone(LONDON).date() + timedelta(days=1)
    status["HOLD"] = "TOMORROW’S VERIFIED PRICE SIGNAL UNAVAILABLE"
    if clock and fresh and clock.astimezone(LONDON).date() == tomorrow:
        clubs = {pid: t.get("short_name") for pid, t in teams.items()}
        candidates = [_row(p, clubs, clock) for p in players.values()]
        falling = sorted((r for r in candidates if r is not None and r["expected_progress"] < 0
                          and r["likelihood"] < 0),
                         key=lambda r: (r["likelihood"], r["expected_progress"], r["progress"], r["id"]))
        actions["HOLD"] = [dict(directory[r["id"]], signal=f"↓ {abs(r['likelihood'])}/5") for r in falling[:3]]
        status["HOLD"] = LABELS["HOLD"] if actions["HOLD"] else "NO VERIFIED PRICE-DROP CANDIDATES"
    return dict(actions=actions, status=status, directory=directory)


def _fixtures(row, *, voice=False, compact=False):
    games = row.get("short_fixtures", row.get("fixtures", [])) if compact else row.get("fixtures", [])
    if not games:
        return "no scheduled fixture" if voice else "BLANK"
    if voice:
        return " and ".join(f"{venue} to {opponent}" if venue == "away" else f"home to {opponent}"
                            for opponent, venue in games)
    return " / ".join(f"{name} ({'H' if venue == 'home' else 'A'})" for name, venue in games)


def packet(*, market, protect, strict, eo_status, target, footer, exposure_label):
    directory = market["directory"]

    def enrich(rows):
        data = []
        for row in rows[:BOARD_MAX]:
            p = directory.get(row["id"])
            if p is None:
                p = dict(row, fixtures=[], xpts=None)
            data.append(dict(row, **{k: v for k,v in p.items() if k != "id"}))
        return data

    left, right = enrich(protect), enrich(strict)
    picks = {}
    for subset in (left[:FEATURED], right[:FEATURED], *(market["actions"][key] for key in CATEGORIES)):
        for row in subset:
            picks.setdefault(row["id"], row)
    return dict(gw=target, protect=left, strict=right, eo_status=eo_status,
                actions=market["actions"], action_status=market["status"], featured=list(picks.values()),
                footer=footer, exposure_label=exposure_label)


def narrate(board):
    intro = f"Ownership pressure for Gameweek {board['gw']}. Here is the next fixture and projected points for each featured player."
    phrases, blocks = [], [intro]
    for i, row in enumerate(board["featured"], 1):
        anchor = f"Player {i} is {row['full_name']}"
        match = _fixtures(row, voice=True)
        pts = row["xpts"]
        line = f"{anchor}. {match[0].upper() + match[1:]}; {pts:.2f} projected points." if pts is not None else (
            f"{anchor}. {match[0].upper() + match[1:]}; no verified one-gameweek points projection.")
        blocks.append(line)
        phrases.append(anchor)
    return " ".join(blocks), phrases


def _esc(value):
    return escape(str(value), quote=True)


def render(board, cues, duration, visual, header, footer, base_css):
    featured = board["featured"]
    ticks = [float(t) for t in cues]
    if len(ticks) != len(featured) or any(not 0 < a < b for a,b in zip(ticks, [*ticks[1:], duration])):
        raise ValueError("Ownership Pressure narration cues are missing or unordered")

    def pts(p):
        return f"{p['xpts']:.2f}" if p['xpts'] is not None else "—"

    def identity(p):
        return (f'<strong class="name">{_esc(p["name"])}</strong><small>{_esc(p.get("club","—"))} · {_esc(p.get("pos","—"))}'
                + (f' · {p["historical_avg_minutes"]:.0f} AVG MIN' if "historical_avg_minutes" in p else "") + "</small>")

    def panel(title, rows, signal, missing="", columns=""):
        body = []
        for rank, p in enumerate(rows, 1):
            v = signal(p)
            body.append(f'<div class="row" data-player="{int(p["id"])}"><span class="rank">{rank:02d}</span>'
                        f'<div class="bio">{identity(p)}</div><span class="fixture">{_esc(_fixtures(p, compact=True))}</span>'
                        f'<b class="xpts">{pts(p)}</b><b class="signal">{_esc(v)}</b></div>')
        empty = f'<p class="empty">{_esc(missing)}</p>' if not rows else ""
        return (f'<section class="panel"><h2>{_esc(title)}</h2>'
                f'<div class="colhead"><span>#</span><span>PLAYER</span><span>FIXTURE</span>'
                f'<span>1GW xPTS</span><span>{_esc(columns)}</span></div>'
                + "".join(body) + empty + '</section>')

    protected = panel("PROTECT RANK", board["protect"],
                      lambda p: f"{p['exposure']:.1f}%", columns=board["exposure_label"])
    attack = panel("RANK ATTACK · STRICT EO", board["strict"],
                   lambda p: f"{p['exposure']:.2f}% / {p['fixture_fdr']:g}", board["eo_status"], "EO / FDR")
    badges = {"BUY":"IN", "SELL":"OUT", "HOLD":"FALL BAND"}
    markets = "".join(panel(key + " · " + board["action_status"][key], board["actions"][key],
                            lambda p: p["signal"], board["action_status"][key], badges[key])
                      for key in CATEGORIES)
    cards = []
    for p, start, end in zip(featured, ticks, [*ticks[1:], duration]):
        img = visual(p).get("src")
        img = f'<img src="{_esc(img)}" alt="">' if img else ""
        price = f"£{p['price']:.1f}m" if p.get("price") is not None else "—"
        cards.append(f'<article class="feature" data-player="{int(p["id"])}" data-start="{start:.3f}" data-end="{end:.3f}">'
                     f'<div class="picture">{img}</div><div class="player-name">{_esc(p["full_name"])}</div>'
                     f'<div class="club">{_esc(p.get("club","—"))} · {_esc(p.get("pos","—"))} · {price}</div>'
                     f'<div class="fixture-detail">{_esc(_fixtures(p))}</div>'
                     f'<div class="hero-points"><strong>{pts(p)}</strong> NEXT-GW xPTS</div></article>')
    return ('<!doctype html><html><head><meta charset="utf-8"><title>Ownership Pressure</title><style>'
            + base_css + CSS + '</style></head><body>' + header
            + f'<div class="heading"><h1>OWNERSHIP <span>PRESSURE</span></h1><p>GAMEWEEK {board["gw"]} · FIXTURES &amp; PROJECTED POINTS</p></div>'
            + '<main class="layout"><div class="stage"><div class="standby"><b>OWNERSHIP PRESSURE</b>'
            + '<p>ONE GAMEWEEK AHEAD</p></div>' + "".join(cards)
            + '</div><div class="tables"><div class="ranking">' + protected + attack
            + '</div><div class="market">' + markets + '</div></div></main>'
            + f'<div class="elite {_esc("available" if board["footer"] else "")}">{_esc(board["footer"])}</div>'
            + footer + SCRIPT + '</body></html>')


CSS = """
*{box-sizing:border-box}html,body{margin:0;width:3840px;height:2160px;overflow:hidden}
body{background:radial-gradient(ellipse at 73% 0%,#113c50,#071727 59%,#050e1b);color:#eff8ff;font-family:Inter,Montserrat,Arial,sans-serif;font-variant-numeric:tabular-nums}
.heading{position:absolute;top:202px;left:70px;right:70px;display:flex;justify-content:space-between;align-items:end;border-bottom:3px solid #3b6679;padding-bottom:22px}
h1{font:900 110px/.88 'Bebas Neue',Impact,sans-serif;margin:0;letter-spacing:3px}h1 span{color:#4de9f6}
.heading p{margin:0;font-size:38px;font-weight:800;color:#b8cedb}
.layout{position:absolute;top:354px;left:70px;right:70px;bottom:222px;display:grid;grid-template-columns:1050px minmax(0,1fr);gap:26px}
.stage{position:relative;border:2px solid #3ea7b6;border-radius:28px;background:linear-gradient(145deg,#133c4d,#081725 65%);overflow:visible}
.standby{position:absolute;inset:0;display:grid;place-content:center;text-align:center;color:#75dce4;font:900 76px/.95 'Bebas Neue',Impact,sans-serif}
.standby p{font:700 38px/1 Inter,Arial;color:#b6d3db}
.feature{position:absolute;inset:0;display:grid;grid-template-rows:minmax(0,1fr) auto auto auto auto;gap:20px;padding:48px;overflow:hidden;background:linear-gradient(165deg,#155165,#071929 70%);border-radius:28px;opacity:0;z-index:10;pointer-events:none}
.picture{min-height:0;display:flex;justify-content:center;overflow:hidden}
.picture img{height:100%;width:100%;object-fit:contain;object-position:center bottom}
.player-name{font:900 86px/.98 'Bebas Neue',Impact,sans-serif;overflow-wrap:anywhere;color:#fff}
.club,.fixture-detail{font-size:48px;font-weight:750;color:#c8e7f2;line-height:1.12}
.hero-points{color:#bddbe6;font-size:40px;font-weight:750}
.hero-points strong{font:900 130px/.9 'Bebas Neue',Impact,sans-serif;color:#ffdc73}
.tables{min-width:0;min-height:0;display:grid;grid-template-rows:minmax(0,1fr) 450px;gap:16px}
.ranking,.market{display:grid;gap:14px;min-width:0;min-height:0}
.ranking{grid-template-columns:1fr 1fr}.market{grid-template-columns:repeat(3,minmax(0,1fr))}
.panel{min-width:0;min-height:0;overflow:hidden;border:2px solid #315873;border-radius:20px;background:#091c30;padding:13px;display:flex;flex-direction:column;gap:6px}
h2{font:900 49px/.98 'Bebas Neue',Impact,sans-serif;letter-spacing:1px;color:#7be8ef;margin:0;padding:10px 9px 8px}
.market h2{min-height:64px;font-size:35px;line-height:1.02;color:#ffd886;overflow-wrap:normal}
.row,.colhead{display:grid;grid-template-columns:55px minmax(150px,1.1fr) minmax(115px,1fr) 115px 155px;gap:9px;min-width:0;align-items:center;padding:2px 9px}
.colhead{min-height:38px;letter-spacing:.3px;font-size:23px;font-weight:800;color:#a7c3d2;text-align:center}
.colhead span:nth-child(2),.colhead span:nth-child(3){text-align:left}
.row{height:78px;flex:none;background:#10253c;border-radius:12px;border:2px solid #28445a}
.row.active{background:#194653;border-color:#6ef2ef}.rank{color:#7ff0ec;text-align:center;font-size:32px;font-weight:800}
.bio,.fixture{min-width:0}.bio{display:grid;gap:2px}.name{font:900 37px/.94 'Bebas Neue',Impact,sans-serif;display:block;white-space:nowrap;min-width:0}
.bio small{font-size:20px;color:#a9c8d6}.fixture{font-size:25px;font-weight:650;line-height:1.08;overflow-wrap:anywhere}
.xpts,.signal{text-align:center;white-space:nowrap;font-size:29px;color:#ffda77}.signal{color:#d4e8f1}
.market .row,.market .colhead{grid-template-columns:34px minmax(100px,.95fr) minmax(105px,1fr) 86px 105px;gap:6px;padding-inline:6px}
.market .row{height:93px}.market .colhead{font-size:19px}.market .signal,.market .xpts{font-size:23px}
.empty{margin:16px 8px;color:#ffd886;font-size:28px;font-weight:750;line-height:1.15}
.elite{position:absolute;left:70px;right:70px;bottom:179px;height:37px;color:#ffdc8d;font-size:27px;font-weight:750;text-align:center}
"""
SCRIPT = """<script>
(() => {
 const query=new URLSearchParams(location.search), root=document.documentElement;
 const still=query.has('static'), isVideo=query.has('video')||root.classList.contains('vx-video');
 const rows=[...document.querySelectorAll('.row')], cards=[...document.querySelectorAll('.feature')];
 const standby=document.querySelector('.standby');
 const ease=x=>1-Math.pow(1-Math.max(0,Math.min(1,x)),3);
 let zero=null;
 function frame(){
   if(!still&&isVideo&&!root.classList.contains('vx-run')){requestAnimationFrame(frame);return}
   if(zero===null) zero=performance.now();
   const t=(performance.now()-zero)/1000;
   let active=null;
   for(const card of cards){
     const a=Number(card.dataset.start), b=Number(card.dataset.end);
     const visible=still?card===cards[0]:t>=a&&t<b;
     if(!visible){card.style.opacity='0';continue}
     active=card.dataset.player;
     const enter=still?1:ease((t-a)/.55), exit=still?0:ease((t-(b-.52))/.52);
     const row=rows.find(r=>r.dataset.player===active), r=row?.getBoundingClientRect(), s=card.parentElement.getBoundingClientRect();
     const dx=r?r.left+r.width/2-(s.left+s.width/2):1300, dy=r?r.top+r.height/2-(s.top+s.height/2):0;
     const scale=r?Math.max(.08,Math.min(.22,Math.min(r.width/s.width,r.height/s.height)*.92)):.12;
     card.style.opacity=String(enter*(1-.9*exit));
     card.style.transform='translate('+(-26*(1-enter)+dx*exit)+'px,'+(dy*exit)+'px) scale('+((.97+.03*enter)*(1-exit)+scale*exit)+')';
   }
   for(const row of rows) row.classList.toggle('active',row.dataset.player===active);
   standby.style.visibility=active?'hidden':'visible';
   if(!still) requestAnimationFrame(frame);
 }
 function fitRows(){
   for(const name of document.querySelectorAll('.row .name')){
     let size=37;
     while(name.scrollWidth>name.clientWidth && size>22){
       name.style.fontSize=(--size)+'px';
     }
   }
 }
 (document.fonts?.ready || Promise.resolve()).then(fitRows);
 frame();
})();
</script>"""


def patch_cells(payload):
    cells = payload["cells"]
    audio = "".join(cells[4]["source"])

    def replace(s, old, new):
        if s.count(old) != 1:
            raise ValueError("Ownership Pressure anchor drift: " + old[:65])
        return s.replace(old, new, 1)

    # Keep the incumbent Scene 3 analytical pool and the exact models used downstream.
    start = audio.index("_s3_p1, _s3_p2, _s3_p3, _s3_p4, _s3_p5 = ")
    end = audio.index("_s3_audit_path = ", start)
    audio = audio[:start] + '''from day2.ownership_attack import build_market as _vx_mkt_build, select as _vx_mkt_select, packet as _vx_mkt_packet, narrate as _vx_mkt_voice
from day2.elite_transfers import latest as _vx_mkt_elite, copy as _vx_mkt_copy
from day2.shared import get_json as _vx_mkt_get
_vx_mkt_boot = _day2_frozen("bootstrap")
_vx_mkt_fixtures = _day2_frozen("fixtures")
_vx_mkt_clock = _s3_datetime.now(_s3_timezone.utc)
_vx_mkt_selection = SCENE_SELECTION.get("scene_03_split_screen", False)
if _vx_mkt_selection:
    _vx_strict, _vx_strict_status = _vx_mkt_select(
        _s3_rows, safe_eo=_s3_day1_eo_safe, eo_by_id=_s3_day1_eo_by_id,
        protected_ids=_s3_high_ids, events=events, target=int(target_gw),
        fetch=lambda gw: _vx_mkt_get(f"{API_BASE}/event/{gw}/live/"),
    )
    _vx_elite = _vx_mkt_elite(_vx_mkt_boot, now=_vx_mkt_clock)
else:
    _vx_strict, _vx_strict_status, _vx_elite = [], "NOT SELECTED", {"state": "NOT SELECTED"}
_vx_mkt = _vx_mkt_build(_vx_mkt_boot, _vx_mkt_fixtures, _vx_day2_math.players,
                       int(target_gw), now=_vx_mkt_clock)
_vx_mkt_board = _vx_mkt_packet(market=_vx_mkt, protect=_s3_high, strict=_vx_strict,
    eo_status=_vx_strict_status, target=int(target_gw), footer=_vx_mkt_copy(_vx_elite)[0],
    exposure_label=_s3_exposure_label)
_vx_mkt_script, _vx_mkt_anchors = _vx_mkt_voice(_vx_mkt_board)
scene3_narration = vx_full_word_narration(_vx_mkt_script, context="Scene 3 one-gameweek market board")
scene3_audio_path = os.path.join(AUDIO_DIR, "scene_03_ryan.mp3")
if _vx_mkt_selection:
    asyncio.run(vx_generate_voiceover(scene3_narration, scene3_audio_path, mood="analysis", context="Scene 3 market board"))
    scene3_duration = vx_audio_duration(scene3_audio_path, buffer=2.2)
    _vx_mkt_cues = [vx_tts_phrase_time(scene3_audio_path, vx_full_word_narration(a, context="Scene 3 featured player"))
                    for a in _vx_mkt_anchors]
    if not 8 <= scene3_duration <= 150:
        raise RuntimeError("Ownership Pressure narration is outside its bounded runtime")
else:
    scene3_duration, _vx_mkt_cues = 0.0, []
_vx_mkt_board.update(cues=_vx_mkt_cues)

''' + audio[end:]
    audio = replace(audio, '    "display_low_7": _s3_display_low,',
                    '    "display_low_7": _s3_display_low,\n    "ownership_market_board": _vx_mkt_board,')
    audio = replace(audio, 'print("✅ Scene 3 Fix 3 display: 7 protect + 7 attack • narrated: top 5 + top 5")',
                    'print("✅ Scene 3 Ownership Pressure market board ready")')
    body = '''# SCENE 3 — OWNERSHIP PRESSURE: NEXT-GAMEWEEK MARKET BOARD
from pathlib import Path as _vx_mkt_path
from day2.ownership_attack import render as _vx_mkt_render
if SCENE_SELECTION.get("scene_03_split_screen", False):
    _vx_mkt_scene = SCENE_DATA["scene_03_split_screen"]
    _vx_mkt_visuals = _vx_mkt_scene["ownership_market_board"]
    HTML_SLIDE_PATH = os.path.join(SLIDE_DIR, "slide_02_ownership_pressure.html")
    STATIC_PNG = os.path.join(SLIDE_DIR, "slide_02_ownership_pressure.png")
    vx_replace_output_path(HTML_SLIDE_PATH)
    _vx_mkt_path(HTML_SLIDE_PATH).write_text(_vx_mkt_render(
        _vx_mkt_visuals, _vx_mkt_visuals["cues"], _vx_mkt_scene["duration"], vx_player_visual,
        vx_page_header_html(_vx_mkt_visuals["gw"], "DAY 2 • OWNERSHIP PRESSURE"),
        vx_page_footer_html(_vx_mkt_visuals["gw"]), VX_PAGE_SETUP_CSS), encoding="utf-8")
    asyncio.run(vx_snapshot_png(
        HTML_SLIDE_PATH, STATIC_PNG, width=PNG_WIDTH, height=PNG_HEIGHT, query="?static=1"
    ))
'''
    cells[4]["source"] = audio.splitlines(keepends=True)
    cells[9]["source"] = body.splitlines(keepends=True)
