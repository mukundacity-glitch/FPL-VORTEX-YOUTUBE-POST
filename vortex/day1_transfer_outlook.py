"""Scene 4 transfer tables and evidence-led narration from a single FPL snapshot."""
from datetime import datetime, timezone
from html import escape
import json
import re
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


def build_outlook(bootstrap, fixtures, gameweek, captured_at, *, fdr=(), eo_by_player=None, price_watch=None):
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
            "club_name": full_club_name(teams[team_id], speech=True),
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
    by_id = {p["id"]: p for p in players}
    price_watch = price_watch or {}
    price_tables = {}
    for group in ("risers", "fallers"):
        seen = set()
        price_tables[group] = []
        for row in price_watch.get(group, ()):
            player_id = row.get("id")
            if type(player_id) is not int or player_id not in by_id or player_id in seen:
                continue
            seen.add(player_id)
            price_tables[group].append({
                **by_id[player_id], "progress": number(row.get("progress")),
                "expected_progress": number(row.get("expected_progress")),
                "trend": row.get("trend") if row.get("trend") in {"up","down","flat"} else None,
                "delta": number(row.get("delta")),
            })
            if len(price_tables[group]) == 5:
                break
    return {
        "gameweek": gameweek, "captured": captured_at.astimezone(timezone.utc).isoformat(),
        "title_hook": hook, "focus": headline, "replacements": replacements,
        "categories": {key: rows[:3] for key, rows in market_categories(players).items()},
        "in": incoming_rows, "out": outgoing_rows, **price_tables,
        "price_clock": {key: price_watch.get(key) for key in
                        ("status","source","snapshot_at","next_update_at",
                         "seconds_until_update","timing_source")},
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


def market_briefing(board, name_for):
    """A fixed four-slot spoken briefing, independent from all other scenes."""
    beats = []
    already = set()
    selections = (("in", "Transfer in focus", "in"),
                  ("out", "Transfer out focus", "out"),
                  ("risers", "Price rise watch", "rise"),
                  ("fallers", "Price fall watch", "fall"))
    for group, anchor, row_key in selections:
        choices = board.get(group) or []
        player = next((p for p in choices if p["id"] not in already), choices[0] if choices else None)
        if not player:
            reason = {
                "in": "No qualifying transfers in were recorded.",
                "out": "No qualifying transfers out were recorded.",
                "risers": "No verified forecast shows a price rise.",
                "fallers": "No verified forecast shows a price fall.",
            }[group]
            beats.append(dict(anchor=anchor, row=f"{row_key}-unavailable", text=f"{anchor}. {reason}"))
            continue
        already.add(player["id"])
        name = name_for(player)
        if group in ("in","out"):
            body = f"{name} has {_say_count(player[group])} transfers {group} this Gameweek."
            body += (" Check his expected minutes before following the crowd."
                     if group == "in" else " Check his availability before selling.")
        else:
            direction = "rise" if group=="risers" else "fall"
            reading = player.get("expected_progress")
            if reading is None:
                reading = player.get("progress")
            body = f"{name} is one to watch for a potential price {direction}."
            if reading is not None:
                body += f" The official {direction} signal is at {abs(reading):.1f} percent of its threshold."
            else:
                body += f" Exact progress toward a {direction} is unavailable."
        beats.append(dict(anchor=anchor, row=f"{row_key}-{player['id']}", text=f"{anchor}. {body}"))
    intro = f"Gameweek {board['gameweek']} Market Outlook. Four calls: two transfer moves and two price signals."
    if board.get("risers") or board.get("fallers"):
        intro += " Price forecasts are not guarantees."
    return " ".join([intro, *(beat["text"] for beat in beats),
                     "Now let's see what the Value Board does with it."]), beats


def spoken_card_players(board):
    """Only players who can be discussed by the current market script."""
    rows = {player["id"]: player for side in ("in", "out", "risers", "fallers") for player in board.get(side, ())}
    rows.update((player["id"], player) for player in board.get("replacements", ()))
    return rows


def player_card_cues(words, board, row_cues, duration, *, name_for, normalize):
    """Find every measured player-name mention, including comparisons and alternatives."""
    by_name = {}
    for pid, player in spoken_card_players(board).items():
        key = tuple(normalize(name_for(player)).split())
        if key:
            by_name.setdefault(key, set()).add(pid)
    if not by_name:
        return []
    tokens = [(tok, index) for index, word in enumerate(words)
              for tok in normalize(word.get("text", "")).split()]
    spellings = sorted(by_name, key=len, reverse=True)
    close = tuple(normalize("Now let's see").split())
    mentions = []
    consumed_until = 0
    for offset in range(len(tokens)):
        if offset < consumed_until:
            continue
        first_token, first_word = tokens[offset]
        if offset and tokens[offset-1][1] == first_word:
            continue
        start = float(words[first_word]["start"])
        if tuple(token for token, _ in tokens[offset:offset+len(close)]) == close:
            duration = min(duration, start)
            break
        for spelling in spellings:
            if spelling[0] != first_token or tuple(token for token, _ in tokens[offset:offset+len(spelling)]) != spelling:
                continue
            consumed_until = offset + len(spelling)
            matches = by_name[spelling]
            if len(matches) == 1:
                player_id = next(iter(matches))
            else:
                active = next((c["row"] for c in row_cues if c["start"] <= start < c["end"]), "")
                match = active.split("-")[-1]
                player_id = int(match) if match.isdigit() and int(match) in matches else None
            if player_id is not None and (not mentions or mentions[-1]["player"] != player_id):
                mentions.append({"player": player_id, "start": start})
            break
    for current, end in zip(mentions, [m["start"] for m in mentions[1:]] + [duration]):
        current["end"] = end
    return [cue for cue in mentions if cue["start"] < cue["end"]]


def market_card_fit():
    """Match the intro card geometry in the current broadcast content windows."""
    from .day1_broadcast import CONTENT_HEIGHT, CONTENT_TOP, SCENES

    width, height = 3840, 2160

    def crop(key):
        _, _, top, bottom = SCENES[key]
        scale = min(1, CONTENT_HEIGHT / (bottom - top))
        out_w = 2 * int(width * scale / 2)
        out_h = 2 * int(height * (bottom - top) * scale / 2160)
        x = 2 * ((width - out_w) // 4)
        y = 2 * int((CONTENT_TOP * height / 1080 + (CONTENT_HEIGHT * height / 1080 - out_h) / 2) / 2)
        return out_w / width, out_h / (2 * (bottom - top)), x, y, 2 * top

    ix, iy, il, it, ic = crop("00_intro")
    mx, my, ml, mt, mc = crop("02_fdr")
    intro_right, intro_top = .043, .28  # Shared card's right/top in day1_premium_card.css.
    final_right = il + ix * width * (1 - intro_right)
    final_top = it + iy * (height * intro_top - ic)
    right = 1 - (final_right - ml) / (mx * width)
    top = (mc + (final_top - mt) / my) / height
    return right * 100, top * 100, ix / mx, iy / my


def market_design_css(css):
    """Freeze shared viewport units to the native 4K canvas for Cell 20.

    The intro uses the real output viewport; Market uses a transformed fixed
    canvas. Resolve the shared card's lengths at 3840x2160 before that scale,
    rather than shrinking them a second time on draft renders.
    """
    return re.sub(r"(\d+(?:\.\d+)?)(vw|vh)\b",
                  lambda m: f"{float(m[1]) * (38.4 if m[2] == 'vw' else 21.6):.6f}px",
                  css)


def render(board, cues, assets, captions, logo, *, player_cues=()):
    from .day1_club_palette import club_colour
    def identity(player, index):
        portrait, crest = assets.get(player["id"], ("",""))
        photo_html = f'<img class="portrait" src="{escape(portrait, quote=True)}" alt="">' if portrait else ""
        crest_html = f'<img class="crest" src="{escape(crest, quote=True)}" alt="">' if crest else ""
        price = f" · £{player['price']:.1f}m" if player["price"] is not None else ""
        club = club_colour(player.get("club") or player.get("team_name") or player.get("team_short"))
        return (f'<div class="identity"><span class="rank">{index:02}</span>'
                f'<span class="avatar" style="--club:{club}">{photo_html}</span><div class="name">'
                f'<strong>{escape(player["name"])}</strong>'
                f'<span class="meta">{crest_html}{escape(player["short_position"])}{price}</span></div></div>')

    def price_rows(group, key):
        result = []
        for rank, player in enumerate(board.get(group,[]),1):
            progress, expected, delta = (player.get(k) for k in ("progress","expected_progress","delta"))
            label = f"{progress:+.1f}%" if progress is not None else "—"
            estimate = f'<small>Est. {expected:+.1f}%</small>' if expected is not None else ""
            width = min(abs(progress),100) if progress is not None else 0
            # The live FPL feed doesn't supply ownership delta. Net transfer
            # flow is the clearly labelled, separately auditable proxy.
            net_flow = player.get("net")
            trend = ("↑" if net_flow > 0 else "↓" if net_flow < 0 else "→") if net_flow is not None else "—"
            if delta is None and expected is not None and abs(expected) >= 100:
                # Official published daily step, conditional on this direction
                # actually moving. This is not a guaranteed per-player change.
                delta = .1 if key == "rise" else -.1
            move = ("+" if delta>=0 else "−") + f"£{abs(delta):.1f}m" if delta is not None else ("Watch" if expected is not None else "—")
            result.append(f'<tr id="{key}-{player["id"]}"><td>{identity(player,rank)}</td>'
                          f'<td class="price-progress"><strong>{label}</strong>{estimate}'
                          f'<div class="price-track"><i style="width:{width:.2f}%"></i></div></td>'
                          f'<td class="price-trend">{trend}</td><td class="price-move">{move}</td></tr>')
        if not result:
            result.append('<tr><td colspan="4">No verified forecast on this side</td></tr>')
        return "".join(result)

    columns = '<colgroup><col class="player"><col class="progress"><col class="trend"><col class="move"></colgroup>'

    def table(side, title, subtitle, price_group, price_key, price_title):
        entries = []
        for i, player in enumerate(board[side], 1):
            net = player["net"]
            tone = "positive" if net > 0 else "negative" if net < 0 else ""
            entries.append(f'<tr id="{side}-{player["id"]}"><td>{identity(player,i)}</td>'
                           f'<td>{player["in"]:,}</td><td>{player["out"]:,}</td>'
                           f'<td class="{tone}">{net:+,}</td></tr>')
        if not entries:
            entries.append('<tr><td colspan="4">No qualifying transfers in this snapshot</td></tr>')
        return f'''<section class="panel {side}"><div class="panel-heading">
          <h2>{title}</h2><span>{subtitle}</span></div><table class="transfers">
          <colgroup><col class="player"><col><col><col></colgroup>
          <thead><tr><th>Player</th><th>In</th><th>Out</th><th>Net</th></tr></thead>
          <tbody>{"".join(entries)}</tbody></table>
          <div class="panel-heading price-heading"><h2>{price_title}</h2><span>FPL FORECAST</span></div>
          <table class="price-table">{columns}
          <thead><tr><th>Player</th><th>Progress</th><th>Own. flow*</th><th>If moves</th></tr></thead>
          <tbody>{price_rows(price_group,price_key)}</tbody></table></section>'''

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
    clock = board.get("price_clock") or {}
    status = str(clock.get("status") or "Official price forecast unavailable")
    timing = ""
    if clock.get("next_update_at"):
        from zoneinfo import ZoneInfo
        try:
            planned = datetime.fromisoformat(clock["next_update_at"].replace("Z","+00:00"))
            if planned.utcoffset() is not None:
                uk = planned.astimezone(ZoneInfo("Europe/London"))
                label = "Scheduled" if clock.get("timing_source") == "official_schedule" else "Next"
                timing = f" · {label} {uk:%H:%M} UK · {uk:%d %b}"
        except (ValueError,TypeError,AttributeError):
            pass
    seconds = clock.get("seconds_until_update")
    if timing and type(seconds) is int and 0 <= seconds < 86401:
        hours, minutes = divmod(seconds, 3600)
        timing += f" · {hours:02}:{minutes//60:02}:{minutes%60:02} at capture"
    clock_strip = f'<section class="price-clock"><b>PRICE CHECK</b><span>{escape(status + timing)}</span></section>'
    market_strip = '<section class="market-strip">' + "".join(leaders) + "</section>"
    stamp = datetime.fromisoformat(board["captured"]).strftime("%d %b %Y · %H:%M UTC")
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    spoken_cards = ""
    if player_cues:
        from .day1_intro_feature import player_card
        from .day1_spotlight import broadcast_fonts

        css += broadcast_fonts() + market_design_css(Path(__file__).with_name("day1_premium_card.css").read_text(encoding="utf-8"))
        players = spoken_card_players(board)
        cards = []
        for pid in dict.fromkeys(cue["player"] for cue in player_cues):
            row = players[pid]
            portrait, badge = assets.get(pid, ("", ""))
            owned = number((row.get("element") or {}).get("selected_by_percent"))
            price = row.get("price")
            cards.append(player_card(dict(
                name=row["name"], club=row.get("club_name") or row.get("club") or "",
                position=row["position"], photo=portrait, badge=badge,
                ownership=f"{owned:g}%" if owned is not None and 0 <= owned <= 100 else "",
                price=f"£{price:.1f}m" if price is not None else "",
            ), element_id=f"market-player-{pid}"))
        right, top, fit_x, fit_y = market_card_fit()
        spoken_cards = (f'<div id="market-speaking-player" style="--card-right:{right * 38.4:.6f}px;'
                        f'--card-top:{top * 21.6:.6f}px;--card-fit-x:{fit_x:.8f};--card-fit-y:{fit_y:.8f}">'
                        + "".join(cards) + '</div>')
    payload = json.dumps({"cues": cues, "captions": captions, "playerCues": player_cues}).replace("<", "\\u003c")
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><style>{css}</style>
    <body class="market-outlook"><header>{logo}<div><span>FPL VORTEX</span><span class="market-handle">@FPLVORTEX</span><h1>Market Outlook</h1></div>
    <strong>GAMEWEEK {board['gameweek']}</strong></header>
    <main>{clock_strip}{market_strip}{table("in", "TRANSFER IN", "Highest transfer volume", "risers", "rise", "PRICE RISERS")}
    {table("out", "TRANSFER OUT", "Net-loss leaders", "fallers", "fall", "PRICE FALLERS")}{comparisons}</main>{spoken_cards}
    <footer><span>OFFICIAL FPL · {stamp} · *Net GW transfers</span><span id="caption"></span></footer>
    <script>
    const {{cues,captions,playerCues}}={payload};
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
      let hasDecision=false;
      for(const panel of document.querySelectorAll(".decision-screen")){{
        const active=cue?.row===panel.dataset.row;
        panel.hidden=!active;
        if(active){{
          hasDecision=true;
          panel.style.setProperty("--enter", 1-(1-Math.min(1,Math.max(0,(t-cue.start)/.24)))**3);
          panel.style.setProperty("--fill", Math.max(0,Math.min(1,(t-cue.start-{BAR_DELAY_SECONDS})/{BAR_FILL_SECONDS})));
        }}
      }}
      const playerCue=playerCues.find(c=>t>=c.start&&t<c.end);
      const main=document.querySelector("main");
      main.classList.toggle("decision-active",hasDecision);
      // Comparison screens already contain the complete player analysis.
      const showSpoken = !!playerCue && !hasDecision && !!cue;
      main.classList.toggle("with-spoken-player",showSpoken);
      main.dataset.marketSide = showSpoken ? (/^(in|rise)-/.test(cue.row) ? "in" : "out") : "";
      for(const card of document.querySelectorAll("#market-speaking-player .intro-premium-card")){{
        const active=showSpoken && card.id===`market-player-${{playerCue?.player}}`;
        card.hidden=!active;
        if(active){{
          const ease=1-(1-Math.min(1,Math.max(0,(t-playerCue.start)/.22)))**3;
          card.style.opacity=String(ease);
          card.style.transform=`translateX(${{(1-ease)*76.8}}px) scale(var(--card-fit-x),var(--card-fit-y))`;
        }}
      }}
      caption.textContent=captions.find(c=>t>=c.start&&t<c.end)?.text||"";
    }};
    window.__seek(0);
    window.__ready=true;
    </script></body></html>'''
