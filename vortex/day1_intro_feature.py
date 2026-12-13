"""Day 1 opening-only selections and factual cues from the current FPL snapshot."""
from datetime import datetime, timedelta, timezone
from html import escape, unescape
import math
import re

MIN_OWNERSHIP = 15.0
POSITIONS = {1: "Goalkeeper", 2: "Defender", 3: "Midfielder", 4: "Forward"}


def _decimal(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _stamp(value):
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t if t.utcoffset() is not None else None
    except ValueError:
        return None


def _news(player, now):
    stamp = _stamp(player.get("news_added"))
    if stamp and timedelta(0) <= now - stamp <= timedelta(days=7):
        note = " ".join(re.sub(r"<[^>]*>", " ", unescape(str(player.get("news") or ""))).split())
        if len(note) > 155:
            note = note[:152].rsplit(" ", 1)[0] + "…"
        return note
    return ""


def choose_player(bootstrap, *, now=None, editorial=None):
    """Only eligible high-ownership players, ranked by timely news and current form."""
    now = now or datetime.now(timezone.utc)
    discussed = {pid for opinion in (editorial or {}).get("opinions", [])
                 for pid in opinion.get("players", []) if type(pid) is int}
    candidates = []
    for player in bootstrap.get("elements", []):
        owned = _decimal(player.get("selected_by_percent"))
        if (owned is None or not MIN_OWNERSHIP <= owned <= 100
                or type(player.get("id")) is not int or (_decimal(player.get("minutes")) or 0) <= 0
                or not player.get("web_name") or player.get("element_type") not in POSITIONS
                or player.get("status") in {"u", "n"}):
            continue
        news = _news(player, now)
        available = _decimal(player.get("chance_of_playing_next_round"))
        flag = player.get("status") in {"i", "d", "s"} or (available is not None and 0 <= available < 100)
        form = _decimal(player.get("form"))
        candidates.append(((bool(news and flag), bool(news), flag, player["id"] in discussed,
                            owned, form or 0, -player["id"]), player))
    return max(candidates, key=lambda x: x[0])[1] if candidates else None


def last_six(history, events, fixtures, review):
    """Six distinct completed PL fixtures; a double GW remains two labelled games."""
    settled = {e["id"] for e in events if e.get("finished") is True and e.get("data_checked") is True
               and type(e.get("id")) is int and e["id"] <= review}
    official = {f["id"]: f for f in fixtures if f.get("finished") is True and f.get("event") in settled
                and type(f.get("id")) is int}
    matched = {}
    for row in history:
        fid = row.get("fixture")
        fixture = official.get(fid)
        points = _decimal(row.get("total_points"))
        mins = _decimal(row.get("minutes"))
        if fixture is None or row.get("round") != fixture["event"]:
            continue
        if fid in matched or points is None or not points.is_integer() or not -20 <= points <= 100:
            return []
        if mins is not None and (not mins.is_integer() or not 0 <= mins <= 120):
            mins = None
        kickoff = _stamp(fixture.get("kickoff_time") or row.get("kickoff_time"))
        matched[fid] = (kickoff, int(fixture["event"]), int(points), int(mins) if mins is not None else None)
    rows = sorted(matched.items(), key=lambda x: (x[1][1], x[1][0] or datetime.min.replace(tzinfo=timezone.utc), x[0]))[-6:]
    if len(rows) != 6:
        return []
    return [dict(gw=gw, points=points, mins=mins) for _, (_, gw, points, mins) in rows]


def league_rank(teams, fixtures, team_id):
    if not teams or team_id not in teams:
        return None
    positions = [t.get("position") for t in teams.values()]
    if len(teams) == 20 and all(type(n) is int for n in positions) and set(positions) == set(range(1, 21)):
        return teams[team_id]["position"], "LEAGUE POSITION"
    if len(teams) != 20:
        return None
    table = {club: [0, 0, 0] for club in teams}
    seen = set()
    for f in fixtures:
        if f.get("finished") is not True:
            continue
        h, a = f.get("team_h"), f.get("team_a")
        hg, ag = f.get("team_h_score"), f.get("team_a_score")
        if (h not in table or a not in table or h == a or type(hg) is not int or type(ag) is not int
                or min(hg, ag) < 0 or (h, a) in seen):
            return None
        seen.add((h, a))
        table[h][0] += 3 if hg > ag else int(hg == ag)
        table[a][0] += 3 if ag > hg else int(hg == ag)
        table[h][1] += hg-ag
        table[a][1] += ag-hg
        table[h][2] += hg
        table[a][2] += ag
    points = table[team_id]
    if not seen or list(table.values()).count(points) != 1:
        return None
    # Do not pass a results-only calculation off as the official table.
    return 1 + sum(result > points for result in table.values()), "POSITION BY MATCH RESULTS"


def feature(bootstrap, fixtures, player, history, *, review, name_for,
            photo="", badge="", now=None):
    if not player:
        return {}
    now = now or datetime.now(timezone.utc)
    from .football_identity import full_club_name

    name = name_for({"id": player["id"], "name": player["web_name"]})
    teams = {t["id"]: t for t in bootstrap.get("teams", [])}
    club = teams.get(player.get("team"), {})
    club_name = full_club_name(club, speech=True) if club else ""
    points = last_six(history, bootstrap.get("events", []), fixtures, review)
    own = _decimal(player["selected_by_percent"])
    price = _decimal(player.get("now_cost"))
    form = _decimal(player.get("form"))
    note = _news(player, now)
    status = player.get("status")
    ranking = league_rank(teams, fixtures, player.get("team")) if badge else None
    cues = {"player": name, "signal": "Here is the decision"}
    spoken = [f"{name} is the deadline decision I am watching."]
    if status in {"i", "d", "s"}:
        text = {"i": "the official game flags an injury", "d": "the official game flags his availability as a doubt",
                "s": "the official game flags a suspension"}[status]
        signal = {"i": "Injury flagged", "d": "Availability in doubt", "s": "Suspension flagged"}[status]
    elif len(points) == 6 and all(row["mins"] is not None for row in points) and sum(r["mins"] for r in points[-2:]) <= 110:
        signal = f'{sum(r["mins"] for r in points[-2:])} minutes in the last two games'
        text = "recent playing time deserves a closer look"
    elif form is not None:
        signal = f"Official form rating {form:g}"
        text = "look at the recent form before committing a transfer"
    else:
        signal = "Check minutes and team news before the deadline"
        text = "check the latest team news before you commit"
    spoken.append(f"Here is the decision: {text}.")
    if points:
        cues["chart"] = "Across the last six games"
        spoken.append(f"Across the last six games, he earned {sum(r['points'] for r in points)} Fantasy Premier League points.")
    rank = side = None
    if ranking and club_name:
        rank, side = ranking
        # A unique phrase avoids a name collision with the player or agenda.
        cues["league"] = f"{club_name} sit in position"
        spoken.append(f"{cues['league']} {rank}" + (", based on completed match results." if side != "LEAGUE POSITION" else "."))
    return dict(name=name, club=club_name, position=POSITIONS[player["element_type"]],
                ownership=f"{own:g}%", price=f"£{price / 10:.1f}m" if price and price > 0 else "",
                signal=signal, news=note, bars=points, rank=rank, rankLabel=side,
                photo=photo, badge=badge, cues=cues, speech=spoken)


def markup(data, logo):
    def esc(value):
        return escape(str(value or ""), quote=True)

    def image(src, label, cls):
        return (f'<img class="{cls}" src="{esc(src)}" alt="{esc(label)}">'
                if str(src).startswith("data:image/png;base64,") else "")

    mark = ('<div class="intro-logo">' + (logo or '<b>FPL<br>VORTEX</b>') + '</div>')
    if not data.get("name"):
        return mark, "", "", ""
    card = player_card(data, image=image, esc=esc)
    note = f'<p>{esc(data["news"])}</p>' if data["news"] else ""
    signal = f'<div id="intro-signal"><span>{"OFFICIAL TEAM NEWS" if note else "THE WATCH POINT"}</span><strong>{esc(data["signal"])}</strong>{note}</div>'
    rank = (f'<div id="intro-league">{image(data["badge"], data["club"], "intro-rank-crest")}'
            f'<div><span>{esc(data["rankLabel"])}</span><div class="intro-rank-window">'
            f'<b data-position="{data["rank"]}">{data["rank"]}</b></div></div></div>') if data["rank"] else ""
    bars = data["bars"]
    if not bars:
        return mark, card, signal + rank, ""
    low = min(0, *(r["points"] for r in bars))
    high = max(1, *(r["points"] for r in bars))
    baseline = -low / (high-low) * 100
    groups = []
    for row in bars:
        val = row["points"]
        height = abs(val) / (high-low) * 100
        offset = baseline - height if val < 0 else baseline
        groups.append(f'<div class="intro-bar-group"><div class="intro-bar-track">'
                      f'<div class="intro-bar{" negative" if val < 0 else ""}" style="--size:{height:.4f}%;--floor:{offset:.4f}%">'
                      f'<b>{val}</b></div></div><strong>GW{row["gw"]}</strong></div>')
    chart = (f'<div id="intro-chart"><span>LAST SIX GAMES</span><div class="intro-bars" '
             f'style="--baseline:{baseline:.4f}%">{"".join(groups)}</div></div>')
    return mark, card, signal + rank, chart


def player_card(data, *, element_id="intro-player", kicker="PLAYER IN FOCUS", image=None, esc=None):
    """The same rendered card component for the Intro and spoken show cues."""
    esc = esc or (lambda value: escape(str(value or ""), quote=True))
    image = image or image_tag
    portrait = image(data.get("photo"), data["name"], "intro-photo")
    crest = image(data.get("badge"), data["club"], "intro-small-crest")
    price = f'<div><small>PRICE</small><strong>{esc(data["price"])}</strong></div>' if data.get("price") else ""
    owned = (f'<div><small>OWNERSHIP</small><strong>{esc(data["ownership"])}</strong></div>'
             if data.get("ownership") else "")
    card = (f'<aside class="intro-premium-card" id="{esc(element_id)}"><div class="intro-card-kicker">{esc(kicker)}</div>'
            f'<div class="intro-portrait">{portrait}{crest}</div><h3>{esc(data["name"])}</h3>'
            f'<div class="intro-player-meta">{esc(data["position"])} / {esc(data["club"])}</div>'
            f'<div class="intro-card-stats">{owned}'
            f'{price}</div></aside>')
    return card


def image_tag(src, label, css_class):
    if not isinstance(src, str) or not src.startswith("data:image/png;base64,"):
        return ""
    return f'<img class="{escape(css_class)}" src="{escape(src, quote=True)}" alt="{escape(label, quote=True)}">'


def official_matchups(fixtures, next_gw, team_media):
    """Only indexed fixtures and authentic crest pairs; no invented matchup."""
    eligible = sorted((f for f in fixtures if f.get("event") == next_gw
                       and f.get("kickoff_time") and f.get("finished") is not True),
                      key=lambda f: (str(f["kickoff_time"]), f.get("id",0)))
    result = []
    for match in eligible:
        home = team_media.get(match.get("team_h"), {})
        away = team_media.get(match.get("team_a"), {})
        if home.get("badge") and away.get("badge") and home.get("name") and away.get("name"):
            result.append((home["badge"],home["name"],away["badge"],away["name"]))
    return result


def review_highlight(bootstrap, review_gw, *, name_for, art_for, teams):
    """Return only the actually identified event leader and exact reported points."""
    row = next((e for e in bootstrap.get("events", []) if e["id"] == review_gw), {})
    ev = row.get("top_element_info") or {}
    leader = next((p for p in bootstrap.get("elements", [])
                   if p["id"] == row.get("top_element") == ev.get("id")), None)
    pts = _decimal(ev.get("points"))
    if not leader or not leader.get("web_name") or pts is None or not pts.is_integer():
        return {}
    club = teams.get(leader.get("team"), {})
    name = name_for({"id": leader["id"], "name": leader["web_name"]})
    owned = _decimal(leader.get("selected_by_percent"))
    cost = _decimal(leader.get("now_cost"))
    return dict(name=name, club=club.get("name", ""), position=POSITIONS.get(leader.get("element_type"), ""),
                ownership=f"{owned:g}%" if owned is not None and 0 <= owned <= 100 else "",
                price=f"£{cost/10:.1f}m" if cost and cost > 0 else "", photo=art_for(leader),
                badge=club.get("badge", ""), points=int(pts))
