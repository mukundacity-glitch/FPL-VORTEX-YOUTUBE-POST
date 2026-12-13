"""Scene 4 transfer tables and evidence-led narration from a single FPL snapshot."""
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path

from .day1_player_hero import number
from .day1_scene3 import tile_rating
from .football_identity import full_club_name
from .day1_title import select_title_hook, market_categories, price_change

ROWS = 6
SPOKEN_ROWS = 3
NARRATION_LIMIT = 119
BAR_DELAY_SECONDS = .6
BAR_FILL_SECONDS = .8
CARD_SETTLE_SECONDS = BAR_DELAY_SECONDS + BAR_FILL_SECONDS
ORDINALS = ("first", "second", "third")
AVAILABILITY = {"i": "injured", "s": "suspended", "u": "unavailable", "n": "unavailable"}


def _count(value):
    parsed = number(value)
    return int(parsed) if parsed is not None and parsed >= 0 and parsed.is_integer() else None


def build_outlook(bootstrap, fixtures, gameweek, captured_at, *, fdr=(), eo_by_player=None):
    next_event = [event["id"] for event in bootstrap["events"] if event.get("is_next")]
    if next_event != [gameweek]:
        raise ValueError("Transfer snapshot does not match the official upcoming gameweek")
    teams = {team["id"]: team for team in bootstrap["teams"]}
    ratings = {(int(row["fixture_id"]), int(row["team_id"])): row for row in fdr}
    eo_by_player = eo_by_player or {}
    positions = {p["id"]: (p["singular_name"], p["singular_name_short"])
                 for p in bootstrap["element_types"]}
    upcoming = sorted((fixture for fixture in fixtures if fixture.get("event") == gameweek),
                      key=lambda match: (match.get("kickoff_time") or "", match["id"]))
    players = []
    ranked_points = sorted((v for row in bootstrap["elements"] if (v := number(row.get("total_points"))) is not None), reverse=True)
    for element in bootstrap["elements"]:
        incoming = _count(element.get("transfers_in_event"))
        outgoing = _count(element.get("transfers_out_event"))
        cost = _count(element.get("now_cost"))
        if incoming is None or outgoing is None or not element.get("web_name"):
            continue
        team_id = element["team"]
        position, short_position = positions[element["element_type"]]
        fdr_side = "defence" if short_position in ("DEF", "GK") else "attack"
        opponents = [full_club_name(teams[f["team_a"] if f["team_h"] == team_id else f["team_h"]], speech=True)
                     for f in upcoming if team_id in (f["team_h"], f["team_a"])]
        players.append({
            "id": element["id"], "name": element["web_name"], "team": team_id,
            "club": teams[team_id].get("short_name") or full_club_name(teams[team_id], speech=True),
            "position": position, "short_position": short_position,
            "price": cost / 10 if cost is not None else None,
            "eo": number(eo_by_player.get(element["id"])),
            "in": incoming, "out": outgoing, "net": incoming - outgoing,
            "price_change": price_change(element.get("cost_change_event")),
            "form": number(element.get("form")), "status": element.get("status"),
            "chance": number(element.get("chance_of_playing_next_round")),
            "opponents": opponents, "element": element,
            "season_points": number(element.get("total_points")),
            "season_rank": (1 + sum(v > number(element.get("total_points")) for v in ranked_points)
                            if number(element.get("total_points")) is not None else None),
            "season_minutes": _count(element.get("minutes")),
            "season_starts": _count(element.get("starts")),
            "xgi90": number(element.get("expected_goal_involvements_per_90")),
            "goals": _count(element.get("goals_scored")),
            "assists": _count(element.get("assists")),
            "yellow_cards": _count(element.get("yellow_cards")),
            "fixture_run": [
                {"gw": match["event"], "opponent": teams[match["team_a"] if match["team_h"] == team_id else match["team_h"]].get("short_name") or full_club_name(teams[match["team_a"] if match["team_h"] == team_id else match["team_h"]], speech=True),
                 "venue": "H" if match["team_h"] == team_id else "A",
                 **tile_rating(ratings.get((match["id"], team_id), {}).get(f"{fdr_side}_fdr_model"))}
                for match in sorted(fixtures, key=lambda m: (m.get("event") or 99, m.get("kickoff_time") or "", m["id"]))
                if type(match.get("event")) is int and gameweek <= match["event"] <= gameweek + 4
                and team_id in (match["team_h"], match["team_a"])
            ],
        })
    if not players:
        raise ValueError("Official FPL snapshot has no usable player transfer counts")
    hook = select_title_hook(players, gameweek)
    incoming_rows = sorted((p for p in players if p["in"] > 0), key=lambda p: (-p["in"], -p["net"], p["id"]))[:ROWS]
    outgoing_rows = sorted((p for p in players if p["net"] < 0), key=lambda p: (p["net"], -p["out"], p["id"]))[:ROWS]
    # The headline must be discussed even if gross sales and net sales rank differently.
    headline = next((p for p in players if p["id"] == hook.get("player_id")), None)
    if headline is not None:
        headline_rows = outgoing_rows if hook["action"] == "sell" else incoming_rows
        if headline["id"] not in {p["id"] for p in headline_rows}:
            headline_rows[-1:] = [headline]
    replacements = []
    if headline is not None and hook["action"] == "sell":
        replacements = sorted((p for p in players if p["id"] != headline["id"]
            and p["position"] == headline["position"] and p["status"] == "a"
            and (p["chance"] is None or p["chance"] == 100) and (p["season_minutes"] or 0) > 0
            and p["price"] is not None and p["net"] > 0),
            key=lambda p: (-p["in"], -p["net"], p["id"]))[:2]
    return {
        "gameweek": gameweek, "captured": captured_at.astimezone(timezone.utc).isoformat(),
        "title_hook": hook, "focus": headline, "replacements": replacements,
        "categories": {key: rows[:3] for key, rows in market_categories(players).items()},
        "in": incoming_rows, "out": outgoing_rows,
    }


def _say_count(count):
    return f"{count:,}" if count < 10000 else f"about {round(count / 1000):,} thousand"


def _evidence(player, *, compact=False):
    chance = player["chance"]
    if status := AVAILABILITY.get(player["status"]):
        return f"FPL lists this player as {status}"
    if chance is not None and 0 <= chance < 100:
        return f"FPL gives this player a {chance:g} percent chance of playing"
    form = player["form"]
    if form is not None:
        return f"recent form is {form:g} points per match"
    if player["opponents"] and not compact:
        return f"the next opponent is {player['opponents'][0]}"
    if player["price"] is not None and not compact:
        return f"the current price is {player['price']:.1f} million pounds"
    return ""


def comparison_plan(board):
    """One deterministic editorial plan for narration and the on-screen cards."""
    hook = board.get("title_hook") or {}
    sides = {}
    for side,action in (("out","sell"),("in","buy")):
        # Gross inflows still belong in the ranked table, but a net seller
        # should never appear as a buy alternative in the same comparison.
        rows = [player for player in board[side] if side == "out" or player["net"] > 0]
        if hook.get("action")==action:
            rows.sort(key=lambda p: p["id"] != hook.get("player_id"))
        sides[side] = rows[:SPOKEN_ROWS]
    sells, buys = sides["out"], sides["in"]
    remaining = dict(enumerate(buys))
    plan = []
    for index,sell in enumerate(sells):
        paired = next((i for i,buy in remaining.items() if buy["id"] != sell["id"] and buy["position"] == sell["position"]), None)
        buy = remaining.pop(paired) if paired is not None else None
        plan.append(("out",index,sell,buy))
        if buy is not None:
            plan.append(("in",paired,buy,sell))
    plan.extend(("in",i,buy,None) for i,buy in remaining.items())
    return plan


def narration(board, name_for, *, compact=False):
    beats = []

    def beat(side, index, player, comparison=None):
        action = "sale" if side == "out" else "buy"
        anchor = f"The {ORDINALS[index]} {action}"
        name = name_for(player)
        line = f"{anchor} is {name}, with {_say_count(player[side])} moving {side}"
        if evidence := _evidence(player, compact=compact):
            line += f"; {evidence}"
        parts = [line + "."]
        if side == "out" and player["id"] == (board.get("title_hook") or {}).get("player_id"):
            from .day1_early_thoughts import focus_speech
            parts.extend(focus_speech(player, board.get("replacements", []), name_for, compact=compact))
        if side == "in" and comparison and player["price"] is not None and comparison["price"] is not None:
            difference = round(player["price"] - comparison["price"], 1)
            if difference:
                parts.append(f"{name} is {abs(difference):.1f} million "
                             f"{'cheaper' if difference < 0 else 'more expensive'} than {name_for(comparison)}.")
        if not compact and player["opponents"] and player["form"] is not None:
            parts.append(f"{name} next faces {player['opponents'][0]}.")
        if side == "in" and comparison and not compact and player["form"] is not None and comparison["form"] is not None:
            gap = round(player["form"] - comparison["form"], 1)
            if abs(gap) >= 1:
                parts.append(f"{name} has {abs(gap):g} {'more' if gap > 0 else 'fewer'} form points per match than {name_for(comparison)}.")
        if side == "in" and comparison:
            a,b = player.get("xgi90"),comparison.get("xgi90")
            if not compact and a is not None and b is not None and min(a,b)>=0 and min(player.get("season_minutes") or 0,comparison.get("season_minutes") or 0)>=450:
                parts.append(f"Expected goal involvements per ninety: {a:.2f} against {b:.2f}.")
            if player["status"] in AVAILABILITY or (player["chance"] is not None and 0 <= player["chance"] < 100):
                parts.append(f"I would wait for the availability update on {name}.")
            elif player["price"] is not None and comparison["price"] is not None and player["price"] < comparison["price"]:
                parts.append(f"Does the saving on {name} actually fund an upgrade?")
            else:
                parts.append(f"Is {name} enough of an upgrade to spend a transfer now?")
        return {"anchor": anchor, "row": f"{side}-{player['id']}", "text": " ".join(filter(None, parts))}

    for side,index,player,comparison in comparison_plan(board):
        beats.append(beat(side,index,player,comparison))
    intro = f"The Gameweek {board['gameweek']} transfer market. The tables show separate totals by player. A popular move still needs a football reason."
    if not beats:
        if board["in"] or board["out"]:
            intro += " Players have moved both ways, but there are no net moves to compare here."
        else:
            intro += (" There is no official transfer activity to rank in this snapshot. "
                      "Check the tables again once the current gameweek window records transfers.")
    return " ".join([intro, *(beat["text"] for beat in beats)]), beats


EXTENDED_NARRATION_LIMIT = 315


def market_history_facts(history, bootstrap, fixtures, review_gw):
    from .day1_brief import _numeric, _recent_hook_points

    events = {e["id"]:e for e in bootstrap.get("events", [])}
    if not _recent_hook_points(history, events, fixtures, review_gw):
        return {}
    weeks = sorted(e["id"] for e in events.values() if e["id"] <= review_gw and
                   e.get("finished") and e.get("data_checked"))[-3:]
    rows = [r for r in history if r.get("round") in weeks]
    facts = {"weeks": len(weeks)}
    for label, fields in (("xgi", ("expected_goals", "expected_assists")), ("shots", ("shots",)),
                           ("minutes", ("minutes",))):
        values = [_numeric(r.get(key)) for r in rows for key in fields]
        if all(v is not None for v in values):
            facts[label] = sum(values)
    return facts


def extended_narration(board, name_for, *, history=None, current_state=None):
    """The new market script, on the same verified rows as the market graphic."""
    from .day1_brief import _numeric

    history = history or {}
    state = current_state or {}
    prices = state.get("selling_prices", {})
    beats = []

    def recent(p, *, minutes=False):
        measures = history.get(p["id"], {})
        weeks = measures.get("weeks")
        if not weeks:
            return ""
        if minutes and "minutes" in measures:
            return f" {name_for(p)} played {measures['minutes']:.0f} minutes over the last {weeks} completed gameweeks. Check his role before buying."
        if "xgi" in measures:
            shots = f" and {measures['shots']:.0f} shots" if "shots" in measures else ""
            return f" Over the last {weeks} completed gameweeks {name_for(p)} had {measures['xgi']:.2f} expected goal involvements{shots}."
        return ""

    plan = sorted(comparison_plan(board), key=lambda item: (item[1], item[0] == "in"))
    for side,index,player,comparison in plan:
        buy = side == "in"
        name = name_for(player)
        anchor = f"The {ORDINALS[index]} {'buy' if buy else 'sale'}"
        count = _say_count(player[side])
        line = f"{anchor} is {name}. {name} has {count} transfers {'in' if buy else 'out'}."
        if side == "out" and index == 0:
            if player["price"] is not None:
                line += f" His price is {player['price']:.1f} million pounds."
            own = _numeric((player.get("element") or {}).get("selected_by_percent"), maximum=100)
            if own is not None:
                line += f" Ownership is {own:g} percent."
        if player.get("form") is not None:
            line += f" {name}'s recent form is {player['form']:g} points per match."
        if side == "out" and index == 0 and player["id"] == board.get("title_hook", {}).get("player_id"):
            line += recent(player)
            choices = board.get("replacements", [])[:2]
            if choices:
                line += " Two replacements to consider." if len(choices) == 2 else " One replacement to consider."
            for i,candidate in enumerate(choices):
                label = name_for(candidate)
                detail = f" at {candidate['price']:.1f} million pounds" if candidate["price"] is not None else ""
                if candidate.get("season_points") is not None:
                    detail += f", with {candidate['season_points']:g} season points"
                line += f" {('First', 'Second')[i]}, {label}{detail}."
            for candidate in choices:
                if not candidate["opponents"]:
                    continue
                line += f" {name_for(candidate)} next faces {' and '.join(candidate['opponents'])}."
                ratings = [_numeric(row.get("rating"), minimum=1, maximum=5) for row in candidate.get("fixture_run", [])]
                if ratings and None not in ratings:
                    line += f" Average model difficulty over that fixture run: {sum(ratings)/len(ratings):.2f}."
            actual_selling = _numeric(prices.get(player["id"]))
            line += (f" Your verified selling price for {name} is {actual_selling:.1f} million pounds."
                     if actual_selling else " Before you decide, check your actual selling price, not the listed price.")
        elif buy:
            if comparison and player["price"] is not None and comparison["price"] is not None:
                other = name_for(comparison)
                if index == 0 and comparison.get("form") is not None:
                    line += f" That compares with {comparison['form']:g} for {other}."
                saving = round(comparison["price"] - player["price"], 1)
                if saving > 0:
                    line += f" At listed prices, {name} is {saving:.1f} million pounds cheaper than {other}. Does the saving on {name} fund an upgrade?"
                elif saving < 0:
                    line += f" At listed prices, {name} costs {-saving:.1f} million pounds more than {other}."
            line += recent(player, minutes=index == 2)
            line += f" The transfer count is not proof that {name}'s form will last."
        else:
            line += recent(player)
            chance = _numeric(player.get("chance"), maximum=100)
            if chance is not None and chance < 100:
                line += f" Fantasy Premier League gives {name} a {chance:g} percent chance of playing."
            if player.get("status") in AVAILABILITY:
                line += f" {name}'s official status is {AVAILABILITY[player['status']]}. Wait for the team update on {name}."
            else:
                line += f" Check {name}'s role and the team news before deciding."
        beats.append({"anchor":anchor, "row":f"{side}-{player['id']}", "text":line})
    intro = (f"Now the Gameweek {board['gameweek']} transfer market. The tables on screen show each player's "
             "transfers separately, in and out. The crowd is moving. The question is whether the football backs it up. "
             "A popular move still needs a football reason.")
    close = ("Is any of this worth a hit? A four-point hit needs four extra points to break even. "
             "A marginal gain is not enough to take on the risk.")
    free,bank = _numeric(state.get("free_transfers"), maximum=5, integral=True),_numeric(state.get("bank"))
    if free is not None and bank is not None:
        close += f" You have {free} free {'transfer' if free == 1 else 'transfers'} and {bank:.1f} million pounds in the bank."
    sell = next((p for side,_,p,_ in plan if side=="out"),None)
    buy = next((p for side,_,p,_ in plan if side=="in"),None)
    if sell and buy:
        close += f" So the market says: {name_for(sell)} is the first sale to review. {name_for(buy)} is the first buy to assess. Check minutes and fixtures before copying the rest of the board."
    close += " Now let's see what the Value Board does with it."
    return " ".join([intro, *(b["text"] for b in beats), close]), beats


def render(board, cues, assets, captions, logo):
    from .day1_club_palette import club_colour
    def table(side, title, subtitle):
        entries = []
        for i, player in enumerate(board[side], 1):
            portrait, crest = assets[player["id"]]
            photo_html = f'<img class="portrait" src="{escape(portrait, quote=True)}" alt="">' if portrait else ""
            crest_html = f'<img class="crest" src="{escape(crest, quote=True)}" alt="">' if crest else ""
            price = f" · £{player['price']:.1f}m" if player["price"] is not None else ""
            net = player["net"]
            tone = "positive" if net > 0 else "negative" if net < 0 else ""
            entries.append(f'''<tr id="{side}-{player['id']}">
              <td><div class="identity"><span class="rank">{i:02}</span><span class="avatar" style="--club:{club_colour(player.get('club') or player.get('team_name') or player.get('team_short'))}">{photo_html}</span>
              <div class="name"><strong>{escape(player['name'])}</strong>
              <span class="meta">{crest_html}{escape(player['short_position'])}{price}</span></div></div></td>
              <td>{player['in']:,}</td><td>{player['out']:,}</td>
              <td class="{tone}">{net:+,}</td></tr>''')
        if not entries:
            entries.append('<tr><td colspan="4">No qualifying transfers in this snapshot</td></tr>')
        return f'''<section class="panel {side}"><div class="panel-heading">
          <h2>{title}</h2><span>{subtitle}</span></div><table>
          <colgroup><col class="player"><col><col><col></colgroup>
          <thead><tr><th>Player</th><th>In</th><th>Out</th><th>Net</th></tr></thead>
          <tbody>{"".join(entries)}</tbody></table></section>'''

    from .day1_early_thoughts import comparison_cards
    comparisons = comparison_cards(board, assets)
    leaders = []
    for key, label in (("rise", "PRICE RISE"), ("fall", "PRICE FALL"), ("in", "MOST TRANSFERRED IN"), ("out", "MOST TRANSFERRED OUT")):
        rows = board.get("categories", {}).get(key, [])
        if rows:
            leader = rows[0]
            value = f"£{leader['price_change']/10:+.1f}m" if key in ("rise", "fall") else f"{leader[key]:,}"
            detail = f"{escape(leader['name'])} · {value}"
        else:
            detail = "No qualifying data"
        leaders.append(f'<div><small>{label}</small><strong>{detail}</strong></div>')
    market_strip = '<section class="market-strip">' + "".join(leaders) + "</section>"
    stamp = datetime.fromisoformat(board["captured"]).strftime("%d %b %Y · %H:%M UTC")
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    payload = json.dumps({"cues": cues, "captions": captions}).replace("<", "\\u003c")
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><style>{css}</style>
    <body><header>{logo}<div><span>FPL VORTEX</span><h1>Market Outlook</h1></div>
    <strong>GAMEWEEK {board['gameweek']}</strong></header>
    <main>{market_strip}{table("in", "Transfers In", "Ranked by transfers in")}
    {table("out", "Transfers Out", "Net-loss leaders + headline")}{comparisons}</main>
    <footer><span>OFFICIAL FPL · {stamp}</span><span id="caption"></span></footer>
    <script>
    const {{cues,captions}}={payload};
    const rows=[...document.querySelectorAll("tbody tr")];
    const caption=document.getElementById("caption");
    window.__seek=t=>{{
      const cue=cues.find(c=>t>=c.start&&t<c.end);
      const progress=cue?Math.min(1,Math.max(0,(t-cue.start)/.24)):0;
      for(const row of rows){{
        const active=cue?.row===row.id;
        row.classList.toggle("active",!!active);
        row.style.setProperty("--highlight",active?1-(1-progress)**3:0);
      }}
      for(const panel of document.querySelectorAll(".decision-screen")){{
        const active=cue?.row===panel.dataset.row;
        panel.hidden=!active;
        if(active)panel.style.setProperty("--fill", Math.max(0,Math.min(1,(t-cue.start-{BAR_DELAY_SECONDS})/{BAR_FILL_SECONDS})));
      }}
      document.querySelector("main").classList.toggle("decision-active",!!cue);
      caption.textContent=captions.find(c=>t>=c.start&&t<c.end)?.text||"";
    }};
    window.__seek(0);
    window.__ready=true;
    </script></body></html>'''
