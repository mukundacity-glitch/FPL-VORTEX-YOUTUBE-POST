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
        threat = [_number(row.get(k)) for k in ("projected_xg", "projected_xa")]
        attack = sum(threat) if all(x is not None for x in threat) else None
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
                               -(r["attack_xgi"] if r["attack_xgi"] is not None else -1),
                               -(r["defense_per90"] if r["defense_per90"] is not None else -1),
                               -r["differential_edge"], -r["historical_avg_minutes"], r["id"]))
    return ranked[:10], "TOP 1K EO · 5–7% · 75+ MIN"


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
    groups = [("PROTECT", left[:FEATURED]), ("ATTACK", right[:FEATURED])]
    groups.extend((key, market["actions"][key]) for key in CATEGORIES)
    for group, subset in groups:
        for row in subset:
            picks.setdefault(row["id"], dict(row, feature_group=group))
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


def render(board, cues, duration, visual, header, footer, base_css, *, transfer_only=False):
    featured = board["featured"]
    ticks = [float(t) for t in cues]
    if len(ticks) != len(featured) or any(not 0 < a < b for a,b in zip(ticks, [*ticks[1:], duration])):
        raise ValueError("Ownership Pressure narration cues are missing or unordered")

    def pts(p):
        return f"{p['xpts']:.2f}" if p['xpts'] is not None else "—"

    def identity(p):
        return (f'<strong class="name">{_esc(p["name"])}</strong><small>{_esc(p.get("club","—"))} · {_esc(p.get("pos","—"))}'
                + (f' · {p["historical_avg_minutes"]:.0f} AVG MIN' if "historical_avg_minutes" in p else "") + "</small>")

    def panel(title, rows, signal, missing="", columns="", group=""):
        body = []
        for rank, p in enumerate(rows, 1):
            v = signal(p)
            body.append(f'<div class="row" data-group="{_esc(group)}" data-player="{int(p["id"])}"><span class="rank">{rank:02d}</span>'
                        f'<div class="bio">{identity(p)}</div><span class="fixture">{_esc(_fixtures(p, compact=True))}</span>'
                        f'<b class="xpts">{pts(p)}</b><b class="signal">{_esc(v)}</b></div>')
        empty = f'<p class="empty">{_esc(missing)}</p>' if not rows else ""
        return (f'<section class="panel"><h2>{_esc(title)}</h2>'
                f'<div class="colhead"><span>#</span><span>PLAYER</span><span>FIXTURE</span>'
                f'<span>1GW xPTS</span><span>{_esc(columns)}</span></div>'
                + "".join(body) + empty + '</section>')

    protected = panel("PROTECT RANK", board["protect"],
                      lambda p: f"{p['exposure']:.1f}%", columns=board["exposure_label"], group="PROTECT")
    attack = panel("RANK ATTACK · STRICT EO", board["strict"],
                   lambda p: f"{p['exposure']:.2f}% / {p['fixture_fdr']:g}", board["eo_status"], "EO / 1ST FDR", group="ATTACK")
    badges = (dict.fromkeys(CATEGORIES, "xMINS") if transfer_only else {"BUY":"IN", "SELL":"OUT", "HOLD":"FALL BAND"})
    markets = "".join(panel(key + " · " + board["action_status"][key], board["actions"][key],
                            lambda p: p["signal"], board["action_status"][key], badges[key], group=key)
                      for key in CATEGORIES)
    cards = []
    for p, start, end in zip(featured, ticks, [*ticks[1:], duration]):
        img = visual(p).get("src")
        img = f'<img src="{_esc(img)}" alt="">' if img else ""
        price = f"£{p['price']:.1f}m" if p.get("price") is not None else "—"
        detail = f'<div class="hero-points"><strong>{pts(p)}</strong> NEXT-GW xPTS</div>'
        if transfer_only:
            metrics = (
                ("NEXT GW xPTS", pts(p)),
                ("EXPECTED MIN", f"{p['minutes']:.0f}"),
                ("NEXT 3 GW xPTS", f"{p['x3']:.1f}"),
                ("OWNERSHIP", f"{p['ownership']:.1f}%"),
            )
            detail = '<dl class="transfer-metrics">' + "".join(
                f'<div><dt>{label}</dt><dd>{_esc(value)}</dd></div>' for label, value in metrics
            ) + "</dl>"
        cards.append(f'<article class="feature" data-group="{_esc(p["feature_group"])}" data-player="{int(p["id"])}" data-start="{start:.3f}" data-end="{end:.3f}">'
                     f'<div class="feature-label">{_esc(p["feature_group"])} · GW{board["gw"]}</div><div class="picture">{img}</div><div class="player-name">{_esc(p["full_name"])}</div>'
                     f'<div class="club">{_esc(p.get("club","—"))} · {_esc(p.get("pos","—"))} · {price}</div>'
                     f'<div class="fixture-detail">{_esc(_fixtures(p))}</div>'
                     + detail + '</article>')
    title = "Buy / Sell / Hold" if transfer_only else "Ownership Pressure"
    heading = 'BUY / SELL / <span>HOLD</span>' if transfer_only else 'OWNERSHIP <span>PRESSURE</span>'
    tables = ('<div class="market">' + markets + '</div>' if transfer_only else
              '<div class="ranking">' + protected + attack + '</div><div class="market">' + markets + '</div>')
    return ('<!doctype html><html><head><meta charset="utf-8"><title>' + title + '</title><style>'
            + base_css + CSS + (TRANSFER_CSS if transfer_only else '') + '</style></head><body>' + header
            + f'<div class="heading"><h1>{heading}</h1><p>GAMEWEEK {board["gw"]} · FIXTURES &amp; PROJECTED POINTS</p></div>'
            + '<main class="layout"><div class="stage"><div class="standby"><b>' + title.upper() + '</b>'
            + '<p>ONE GAMEWEEK AHEAD</p></div>' + "".join(cards)
            + '</div><div class="tables">' + tables + '</div></main>'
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
.feature{position:absolute;inset:0;display:grid;grid-template-rows:auto minmax(0,1fr) auto auto auto auto;gap:20px;padding:48px;overflow:hidden;background:linear-gradient(165deg,#155165,#071929 70%);border-radius:28px;opacity:0;z-index:10;pointer-events:none}
.feature-label{font-size:30px;font-weight:900;letter-spacing:1.5px;color:#65f0dd;justify-self:start;border-bottom:2px solid #468e9c;padding-bottom:12px}.picture{min-height:0;display:flex;justify-content:center;overflow:hidden}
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
.market h2{min-height:64px;font-size:32px;line-height:1.05;color:#ffd886;overflow-wrap:anywhere}
.row,.colhead{display:grid;grid-template-columns:55px minmax(150px,1.1fr) minmax(115px,1fr) 115px 155px;gap:9px;min-width:0;align-items:center;padding:2px 9px}
.colhead{min-height:38px;letter-spacing:.3px;font-size:23px;font-weight:800;color:#a7c3d2;text-align:center}
.colhead span:nth-child(2),.colhead span:nth-child(3){text-align:left}
.row{height:78px;flex:none;background:#10253c;border-radius:12px;border:2px solid #28445a}
.row.active{background:#194653;border-color:#6ef2ef}.row.parked{box-shadow:inset 5px 0 #ffd886;border-color:#ffd886}.rank{color:#7ff0ec;text-align:center;font-size:32px;font-weight:800}
.bio,.fixture{min-width:0}.bio{display:grid;gap:2px}.name{font:900 37px/.94 'Bebas Neue',Impact,sans-serif;display:block;white-space:nowrap;min-width:0}
.bio small{font-size:20px;color:#a9c8d6;overflow-wrap:anywhere}.fixture{font-size:25px;font-weight:650;line-height:1.08;overflow-wrap:anywhere}
.xpts,.signal{text-align:center;white-space:nowrap;font-size:29px;color:#ffda77}.signal{color:#d4e8f1}
.market .row,.market .colhead{grid-template-columns:34px minmax(100px,.95fr) minmax(105px,1fr) 86px 105px;gap:6px;padding-inline:6px}
.market .row{height:84px}.market .colhead{font-size:19px}.market .signal,.market .xpts{font-size:23px}
.empty{margin:16px 8px;color:#ffd886;font-size:28px;font-weight:750;line-height:1.15}
.elite{position:absolute;left:70px;right:70px;bottom:179px;height:37px;color:#ffdc8d;font-size:27px;font-weight:750;text-align:center}
"""
TRANSFER_CSS = """
.layout{grid-template-columns:1220px minmax(0,1fr)}
.tables{grid-template-rows:minmax(0,1fr)}
.market{grid-template-columns:minmax(0,1fr);grid-template-rows:repeat(3,minmax(0,1fr));align-items:stretch}
.market .panel{padding:18px 22px;gap:9px;background:#102233;border-color:#365266}
.market h2{font-size:58px;min-height:66px;line-height:1.03;padding:2px 8px}
.market .row,.market .colhead{grid-template-columns:70px minmax(300px,1.3fr) minmax(240px,1fr) 280px 250px;gap:18px;padding-inline:12px}
.market .row{height:99px;position:relative;background:#12283c}
.market .colhead{font-size:34px;min-height:45px}
.market .name{font-size:44px;line-height:1.12}.market .bio small{font-size:29px}
.market .rank,.market .fixture,.market .signal,.market .xpts{font-size:37px}
.market .row.active{background:#194053;border-color:var(--decision);box-shadow:inset 9px 0 var(--decision)}
.market .row.active::after{content:"";position:absolute;bottom:0;left:0;right:0;height:6px;
  background:var(--decision);transform-origin:left;transform:scaleX(var(--narration-progress,0))}
.stage,.feature{background:linear-gradient(155deg,#173c52,#102233 65%);border-color:#365266}
.feature{padding:34px;gap:15px}
.feature-label{color:var(--decision);font-size:39px;background:#102233;border:2px solid #365266;
  border-radius:10px;padding:10px 18px}
.feature .player-name{font-size:95px;color:#f9f8f2}
.feature .club,.feature .fixture-detail{font-size:40px}
.feature .fixture-detail{color:#c1d5d8}
.transfer-metrics{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:0}
.transfer-metrics div{background:#132c40;border:2px solid #365266;border-radius:16px;padding:17px}
.transfer-metrics dt{font-size:32px;font-weight:750;color:#c1d5d8}
.transfer-metrics dd{font-size:70px;line-height:1.02;font-weight:900;margin:5px 0 0;color:#f9f8f2}
.transfer-metrics div:first-child dd{color:#9adcd9}
.market .panel:nth-child(1),.feature[data-group=BUY]{--decision:#65f0b8}
.market .panel:nth-child(2),.feature[data-group=SELL]{--decision:#ff8994}
.market .panel:nth-child(3),.feature[data-group=HOLD]{--decision:#ffdc73}
.market .panel h2{color:var(--decision)}
@media(prefers-reduced-motion:reduce){.market .row.active::after{display:none}}
"""

SCRIPT = """<script>
(() => {
 const query=new URLSearchParams(location.search), root=document.documentElement;
 const still=query.has('static'), isVideo=query.has('video')||root.classList.contains('vx-video');
 const rows=[...document.querySelectorAll('.row')], cards=[...document.querySelectorAll('.feature')];
 const standby=document.querySelector('.standby'), reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const ease=x=>1-Math.pow(1-Math.max(0,Math.min(1,x)),3);
 function key(node){return node.dataset.group+':'+node.dataset.player}
 const targets=new Map(rows.map(row=>[key(row),row]));
 const beats=cards.map(el=>({el,id:key(el),start:Number(el.dataset.start),end:Number(el.dataset.end)}));
 let zero=null,lastBeat=null,lastRow=null,lastParked=null;
 function draw(t){
   const current=still?beats[0]:beats.find(beat=>t>=beat.start&&t<beat.end);
   if(lastBeat!==current){if(lastBeat) lastBeat.el.style.opacity='0';lastBeat=current;}
   const row=current?targets.get(current.id):null;
   if(lastRow!==row){lastRow?.classList.remove('active');row?.classList.add('active');lastRow=row;}
   if(current){
     const {el,start,end}=current, span=end-start;
     if(row && el.querySelector('.transfer-metrics')){
       row.style.setProperty('--narration-progress', String(Math.max(0,Math.min(1,(t-start)/span))));
     }
     const entrance=Math.min(.48,span*.25), departure=Math.min(.44,span*.25);
     const enter=still||reduce?1:ease((t-start)/entrance);
     const exit=still||reduce?0:ease((t-(end-departure))/departure);
     const r=exit&&row?row.getBoundingClientRect():null;
     const s=r?el.parentElement.getBoundingClientRect():null;
     const dx=r?r.left+r.width/2-(s.left+s.width/2):0, dy=r?r.top+r.height/2-(s.top+s.height/2):0;
     const scale=r?Math.max(.08,Math.min(.22,Math.min(r.width/s.width,r.height/s.height)*.92)):1;
     el.style.opacity=String(enter*(1-.9*exit));
     el.style.transform='translate('+(-22*(1-enter)+dx*exit)+'px,'+(dy*exit)+'px) scale('+((.98+.02*enter)*(1-exit)+scale*exit)+')';
   }
   const parked=still?null:beats.find(beat=>t>=beat.end&&t<beat.end+.42);
   const parkedRow=parked?targets.get(parked.id):null;
   if(lastParked!==parkedRow){lastParked?.classList.remove('parked');parkedRow?.classList.add('parked');lastParked=parkedRow;}
   standby.style.visibility=current?'hidden':'visible';
 }
 let manual=false;
 window.__ownershipSeek=t=>{manual=true;draw(Math.max(0,Number(t)||0));};
 function frame(){
   if(manual) return;
   if(!still&&isVideo&&!root.classList.contains('vx-run')){requestAnimationFrame(frame);return}
   if(zero===null) zero=performance.now();
   draw((performance.now()-zero)/1000);
   if(!still) requestAnimationFrame(frame);
 }
 function fitRows(){
   for(const name of document.querySelectorAll('.row .name')){
     let size=document.querySelector('.transfer-metrics') ? (parseFloat(getComputedStyle(name).fontSize)||37) : 37;
     while(name.scrollWidth>name.clientWidth && size>22){
       name.style.fontSize=(--size)+'px';
     }
     if(name.scrollWidth>name.clientWidth){name.style.whiteSpace='normal';name.style.overflowWrap='anywhere';}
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
if not _vx_day2_math.weeks or int(target_gw) != _vx_day2_math.weeks[0]:
    raise ValueError("Ownership Pressure market forecast gameweek does not match the selected edition")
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
