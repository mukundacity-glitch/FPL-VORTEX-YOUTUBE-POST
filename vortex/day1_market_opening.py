"""Day 1 opening: transfer activity selects candidates, observed evidence decides."""
from datetime import datetime
from html import escape
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from .day1_transfer_outlook import _count, AVAILABILITY
from .day1_player_hero import number
from .football_identity import full_club_name

NARRATION_LIMIT = 210
AGENDA = ("Is He a Sell?", "My Gameweek Review", "The Numbers Behind the Points", "The Value Board")
THEME = "MY GAMEWEEK REVIEW DAY 1: Early Thoughts"


def episode_title(name):
    title = f"Is It Time to Sell {name}?! | {THEME}"
    if not name.strip() or len(title) > 100 or any(c in title for c in "<>\n\r"):
        raise ValueError("Market Outlook player name does not fit a valid YouTube title")
    return title


def display_name(player):
    e = player["element"]
    full = " ".join(str(e.get(k, "")).strip() for k in ("first_name", "second_name")).strip()
    return full if full and len(f"Is It Time to Sell {full}?! | {THEME}") <= 100 else player["name"]


def build(bootstrap, fixtures, gameweek, captured, fetch_history):
    if captured.utcoffset() is None:
        raise ValueError("Market Outlook capture must be timezone-aware")
    next_events = [e["id"] for e in bootstrap["events"] if e.get("is_next")]
    if not next_events:
        future = [(datetime.fromisoformat(e["deadline_time"]), e["id"])
                  for e in bootstrap["events"] if e.get("deadline_time")]
        next_events = [i for d, i in sorted(future) if d > captured][:1]
    if next_events != [gameweek]:
        raise ValueError("Market Outlook requires the official upcoming gameweek")
    teams = {t["id"]: t for t in bootstrap["teams"]}
    positions = {p["id"]: p["singular_name_short"] for p in bootstrap["element_types"]}
    players = [p for p in bootstrap["elements"] if _count(p.get("transfers_in_event")) is not None
               and _count(p.get("transfers_out_event")) is not None and p.get("web_name")]
    sellers = [p for p in players if p["transfers_out_event"] > 0]
    if not sellers:
        raise ValueError("No official outgoing transfer activity to select the Market Outlook subject")
    sell = min(sellers, key=lambda p: (-p["transfers_out_event"], p["id"]))
    buy = sorted((p for p in players if p["id"] != sell["id"] and p["element_type"] == sell["element_type"]
                  and p["transfers_in_event"] > 0 and p.get("status") in ("a", "d")),
                 key=lambda p: (-p["transfers_in_event"], p["id"]))[:2]
    if len(buy) != 2:
        raise ValueError("Market Outlook requires two distinct, available or doubtful same-position alternatives")
    by_fixture = {f["id"]: f for f in fixtures}
    if len(by_fixture) != len(fixtures):
        raise ValueError("Duplicate official fixture IDs in Market Outlook")
    profiles = []
    for p in [sell, *buy]:
        history = fetch_history(p["id"])["history"]
        settled = [h for h in history if h["round"] < gameweek
                   and by_fixture.get(h["fixture"], {}).get("finished") is True]
        settled.sort(key=lambda h: (by_fixture[h["fixture"]].get("kickoff_time") or "", h["fixture"]))
        if len({h["fixture"] for h in settled}) != len(settled):
            raise ValueError("Duplicate player history fixture in Market Outlook")
        if not settled:
            raise ValueError(f"No settled match history for Market Outlook player {p['id']}")
        recent = settled[-3:]
        for h in recent:
            if any(_count(h.get(k)) is None for k in ("minutes", "goals_scored", "assists")):
                raise ValueError("Market Outlook has invalid official match counts")
            if h["minutes"] > 120 or number(h.get("total_points")) is None:
                raise ValueError("Market Outlook has invalid minutes or FPL points")
        upcoming = sorted((f for f in fixtures if not f.get("started") and
                           type(f.get("event")) is int and f["event"] >= gameweek and
                           p["team"] in (f["team_h"], f["team_a"])),
                          key=lambda f: (f.get("kickoff_time") or "9999", f["id"]))[:5]
        def opponent(f):
            return teams[f["team_a"] if f["team_h"] == p["team"] else f["team_h"]]
        def expected(key):
            vals = [number(h.get(key)) for h in recent]
            return round(sum(vals), 3) if all(v is not None and 0 <= v <= 20 for v in vals) else None
        price = _count(p.get("now_cost"))
        if not price:
            raise ValueError("Market Outlook requires an official player price")
        last_return = next((h["round"] for h in reversed(settled)
                            if h["goals_scored"] or h["assists"]), None)
        profiles.append(dict(id=p["id"], name=p["web_name"], team=p["team"], element=p,
                             club=teams[p["team"]]["short_name"], position=positions[p["element_type"]],
                             price=price, last=recent[-1], recent=recent, last_return=last_return,
                             opponent=full_club_name(teams[recent[-1]["opponent_team"]], speech=True),
                             xg=expected("expected_goals"), xa=expected("expected_assists"),
                             xmin_average=round(sum(h["minutes"] for h in recent) / len(recent)),
                             points=sum(h["total_points"] for h in recent),
                             upcoming=[dict(gw=f["event"], opponent=opponent(f)["short_name"],
                                            opponent_name=full_club_name(opponent(f), speech=True),
                                            home=f["team_h"] == p["team"], kickoff=f.get("kickoff_time"),
                                            fdr=f.get("team_h_difficulty" if f["team_h"] == p["team"] else
                                                      "team_a_difficulty")) for f in upcoming]))
    target = profiles[0]
    low_minutes = sum(h["minutes"] < 60 for h in target["recent"])
    no_return = all(not h["goals_scored"] and not h["assists"] for h in target["recent"])
    out = AVAILABILITY.get(sell["status"])
    verdict = "SELL" if out or (len(target["recent"]) == 3 and no_return and low_minutes >= 2) else "HOLD"
    reason = ("FPL lists him as " + out if out else
              "he has no attacking return and fewer than sixty minutes in at least two of his last three matches"
              if verdict == "SELL" else "the recent returns and minutes don't make a clear case to force a transfer")
    return dict(gameweek=gameweek, captured=captured.isoformat(), players=profiles, verdict=verdict, reason=reason,
                title_name=display_name(target), title=episode_title(display_name(target)))


def decisions(board):
    target, *options = board["players"]
    cheaper = [p["name"] for p in options if p["price"] < target["price"]]
    return (
        ("Free transfer", "Make the move if the replacement is a clear upgrade." if board["verdict"] == "SELL"
         else "Keep him unless the move solves a bigger problem."),
        ("No free transfer", "Do not take a hit just for this move. Revisit it if a wider squad move justifies the cost."),
        ("Need funds", "Compare your actual selling price with " + " or ".join(cheaper) + " before counting any savings."
         if cheaper else "Neither alternative is cheaper at current prices. Keep the transfer if it does not free funds."),
    )


def narration(board, name_for, *, compact=False):
    target, first, second = board["players"]
    gw = board["gameweek"]
    add = []
    def beat(row, anchor, text):
        add.append(dict(row=row, anchor=anchor, text=text))
    beat("hook", "Is it time to sell", f"Is it time to sell {name_for(target)}?")
    beat("agenda", "Here are my early thoughts", f"Here are my early thoughts for Gameweek {gw}.")
    for i, (anchor, text) in enumerate(zip(
        ("First the sell call", "Then my gameweek review", "Next the numbers behind the points", "Finally the value board"),
        ("First, the sell call.", "Then, my gameweek review.", "Next, the numbers behind the points.", "Finally, the value board."),
    ), 1):
        beat(f"agenda-{i}", anchor, text)
    beat("model", "At FPL Vortex", "At FPL Vortex, I start with where the threat is coming from: chances to score and chances created. "
         "Then I ask who's likely to get the minutes, how the fixtures change that outlook, and whether the upgrade is worth "
         "the cash or the transfer. One big score isn't enough on its own.")

    for i, (p, anchor) in enumerate(zip((target, first, second),
                                      ("Here's the sell case", "My first alternative", "My second alternative"))):
        h = p["last"]
        recent = " ".join((f"Against {p['opponent']}, he played {h['minutes']} minutes and got {h['total_points']} FPL {'point' if h['total_points'] == 1 else 'points'}.",
                           f"That's {p['points']} points across his last {len(p['recent'])} settled fixtures, averaging "
                           f"{p['xmin_average']} actual minutes."))
        if p["xg"] is not None and p["xa"] is not None and not compact:
            recent += f" In that stretch: {p['xg']:.2f} expected goals and {p['xa']:.2f} expected assists."
        opener = ("Here's the sell case." if i == 0 else f"{anchor} is {name_for(p)}.")
        trips = [f"{f['opponent_name']} {'at home' if f['home'] else 'away'}" for f in p["upcoming"][:3]]
        fixture_line = (" Next up: " + ", then ".join(trips) + "." if trips else
                        " No upcoming fixture is confirmed for this club.")
        rating = p["upcoming"][0]["fdr"] if trips else None
        if rating in (1, 2, 3, 4, 5):
            fixture_line += (" FPL rates the first one as tough." if rating >= 4 else
                             " FPL rates the first one as favorable." if rating <= 2 else
                             " FPL puts the first one in the middle for difficulty.")
        if i == 0:
            if not compact:
                recent += " Recent minutes: " + ", ".join(str(r["minutes"]) for r in p["recent"]) + "."
            if p["last_return"] is not None:
                recent += f" His last goal or assist came in Gameweek {p['last_return']}."
            else:
                recent += " No goal or assist appears in his settled league history this season."
            beat("player-0", anchor, f"{opener} {recent}{fixture_line} Would you back him to start in Gameweek {gw}?")
            a, b, c = (row[1] for row in decisions(board))
            beat("decision", "For my squad", f"For my squad, it's a {board['verdict'].lower()}: {board['reason']}. "
                 f"With a free transfer: {a} Without one: {b} If you need funds: {c}")
        else:
            argument = (" He offers more recent minutes per match." if p["xmin_average"] > target["xmin_average"] else
                        " I wouldn't count on an upgrade in minutes from that sample.")
            if p["price"] < target["price"]:
                argument += " His listed price is lower, but check your selling price."
            beat(f"player-{i}", anchor, f"{opener} {recent}{fixture_line}{argument}")
    return " ".join(b["text"] for b in add), add


def render(board, cues, assets, captions, logo, *, layout_test=False):
    from .day1_shared_inputs import workflow_packet
    from .day1_master_presentation import market_css
    import os

    if not layout_test and (not logo or any(
            not all(assets.get(p["id"], ("", ""))) for p in board["players"])):
        raise ValueError("Market Outlook requires the existing logo, player cutouts and club crests")

    def img(url, css):
        return f'<img class="{css}" alt="" src="{escape(url, quote=True)}">' if url else ""

    def panel(i, p):
        portrait, crest = assets[p["id"]]
        h = p["last"]
        fixture_rows = []
        for f in p["upcoming"]:
            at = (datetime.fromisoformat(f["kickoff"]).astimezone(ZoneInfo("America/New_York"))
                  .strftime("%a %I:%M %p %Z") if f["kickoff"] else "TIME TBD")
            fixture_rows.append(f'<li>GW{f["gw"]} · {escape(f["opponent"])} '
                                f'({"H" if f["home"] else "A"}) <small>{at}</small></li>')
        xg, xa = p["xg"], p["xa"]
        expected = (f'{xg:.2f} xG · {xa:.2f} xA · {xg+xa:.2f} xGI'
                    if xg is not None and xa is not None else 'EXPECTED INVOLVEMENT UNAVAILABLE')
        verdict = board["verdict"] if i == 0 else f"ALTERNATIVE {i}"
        return f"""<article class="stage split" id="player-{i}">
          <section class="hero">{img(portrait, 'cutout')}
            <div class="identity">{img(crest, 'crest')}<div><h2>{escape(p['name'])}</h2>
            <p>{escape(p['club'])} · {escape(p['position'])} · £{p['price']/10:.1f}m</p>
            <p><strong>{p['points']} PTS</strong> · {p['xmin_average']} AVG MIN</p>
            <p>{expected} <small>LAST {len(p['recent'])} FIXTURES</small></p>
            <strong class="verdict {verdict.lower()}">{verdict}</strong></div></div></section>
          <aside><h3>LAST MATCH</h3><p>{escape(p['opponent'])}</p>
            <p>{h['minutes']} MIN · {h['total_points']} {'PT' if h['total_points'] == 1 else 'PTS'}</p>
            <div class="track"><div class="fill" style="--minutes:{min(100, h['minutes']/90*100):.2f}%"></div></div>
            <p>{h['goals_scored']} GOALS · {h['assists']} ASSISTS</p>
            <h3>NEXT FIXTURES</h3><ul>{''.join(fixture_rows) or '<li>NONE CONFIRMED</li>'}</ul></aside></article>"""

    p = board["players"][0]
    packet = workflow_packet()
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    if packet:
        graphics = packet["graphics"]
        css += "\n" + market_css(graphics, Path(os.environ["VORTEX_DAY1_SHARED_PROFILE"]))
        c = graphics["colors"]
        css += (f"main{{font-family:'Day1Shared Inter',Arial,sans-serif}}"
                f"main .hero,main aside{{background:linear-gradient(150deg,{c['navy_end']},{c['navy']})}}"
                f"main .sell{{background:{c['red']};color:{c['white']}}}")
    payload = json.dumps({"cues": cues}).replace("<", "\\u003c")
    agenda = "".join(f'<li id="agenda-{i}">{escape(a)}</li>' for i, a in enumerate(AGENDA, 1))
    matrix = "".join(f'<dt>{escape(a)}</dt><dd>{escape(b)}</dd>' for a, b in decisions(board))
    stamp = datetime.fromisoformat(board["captured"]).strftime("%d %b %Y · %H:%M %Z")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><style>{css}</style>
    <body><header>{logo}<h1>Market Outlook</h1><strong>GAMEWEEK {board['gameweek']}</strong></header>
    <main>
      <article class="stage" id="hook">{img(assets[p['id']][0], 'cutout')}
        <div class="hook-label"><h2>{escape(p['name'])}</h2><p>TRANSFER OUT? <svg viewBox="0 0 64 64" width="72" height="72" role="img" aria-label="skeptical">
        <circle cx="32" cy="32" r="28" fill="none" stroke="currentColor" stroke-width="4"/>
        <path d="M15 22l12-5m11 4h11M22 42l20-6" fill="none" stroke="currentColor" stroke-width="4"/>
        <circle cx="22" cy="29" r="3" fill="currentColor"/><circle cx="43" cy="29" r="3" fill="currentColor"/></svg></p></div>
        <strong class="stamp sell">SELL</strong></article>
      <article class="stage" id="agenda"><h2>Early Thoughts</h2><ol>{agenda}</ol></article>
      <article class="stage" id="model"><h2>How FPL Vortex weighs a move</h2>
        <ol><li>EXPECTED THREAT</li><li>MINUTES SECURITY</li><li>FIXTURE DIFFICULTY</li><li>TRANSFER VALUE</li></ol></article>
      {''.join(panel(i, p) for i, p in enumerate(board['players']))}
      <article class="stage" id="decision"><h2>My Call: {board['verdict']}</h2><dl>{matrix}</dl></article>
    </main>
    <footer><span>OFFICIAL FPL · {stamp}</span><span>FPL VORTEX</span></footer>
    <script>
    const {{cues}}={payload};
    const stages=[...document.querySelectorAll(".stage")];
    window.__seek=t=>{{
      const cue=cues.find(c=>t>=c.start&&t<c.end)||(t>0?cues.at(-1):null);
      const id=cue?.row||"hook";
      const key=id.startsWith("agenda-")?"agenda":id;
      const n=id.startsWith("agenda-")?Number(id.slice(7)):0;
      for(const stage of stages){{
        const active=stage.id===key;
        stage.classList.toggle("active",active);
        const span=(cue?.end||5)-(cue?.start||0);
        const local=t-(cue?.start||0);
        stage.style.setProperty("--open",active?Math.max(0,Math.min(1,local/.32)):0);
        if(stage.id==="hook"){{
          const stamp=stage.querySelector(".stamp");
          stamp.style.opacity=local>=Math.min(1.9,span*.55)?1:0;
          stage.querySelector(".hook-label").style.opacity=local>=Math.min(.85,span*.3)?1:0;
          stage.style.transform="translateX("+(-170*Math.max(0,1-(span-local)/.24))+"px)";
        }}
        if(stage.id==="agenda"){{
          [...stage.querySelectorAll("li")].forEach((item,i)=>item.classList.toggle("reveal",i<n));
        }}
      }}
    }};
    window.__seek(0);window.__ready=true;
    </script></body></html>"""


def producer_package(board, cues, script):
    """Private run receipt: cue times are measured from synthesis, not estimates."""
    rows = [{k: v for k, v in p.items() if k != "element"} for p in board["players"]]
    return {
        "title_and_cues": {"title": board["title"], "measured_cues": cues,
                           "hook": "Cutout, then Transfer Out?, then red SELL question beat held until agenda",
                           "agenda": AGENDA},
        "data_and_model": {"gameweek": board["gameweek"], "captured_at": board["captured"],
                           "sources": ["FPL bootstrap-static", "FPL fixtures", "FPL element-summary"],
                           "players": rows, "verdict": board["verdict"], "reason": board["reason"],
                           "decisions": decisions(board),
                           "method": "Transfer activity is used exclusively to select subjects. Verdict uses official availability and observed minutes/returns. This is not an xPts forecast."},
        "narration": {"script": script, "is_sample": False},
        "visual_blueprint": {"canvas": [3840, 2160], "split": [70, 30],
                             "hero": "Persistent player cutout, identity, current price, recent underlying metrics and verdict",
                             "aside": "Measured cue reveals a CSS minutes bar, settled match output and up to five next fixture cards"},
    }


def market_motion_events(cues):
    events = [dict(sel="#" + c["row"], at=c["start"], dur=.32) for c in cues]
    hook = cues[0]
    span = hook["end"] - hook["start"]
    events += [
        dict(sel="#hook .hook-label", at=hook["start"] + min(.85, span*.3), dur=.04),
        dict(sel="#hook .stamp", at=hook["start"] + min(1.9, span*.55), dur=.04),
        dict(sel="#hook", at=max(hook["start"], hook["end"]-.24), dur=.24),
    ]
    return events
