"""Presentation-only, snapshot-driven player comparison cards.

No forecast calculations, player names, season, deadlines or verdicts are baked in.
Points ranks use competition ranking, and price differences are list-price
differences rather than asserted personal selling proceeds.
"""
from html import escape
from .day1_club_palette import club_colour
from .day1_player_hero import number

POSITION_METRICS = {
    "GK": (("Saves", "saves"), ("Clean sheets", "clean_sheets"), ("Expected goals conceded", "expected_goals_conceded"), ("Goals conceded", "goals_conceded"), ("Bonus", "bonus")),
    "DEF": (("Defensive contributions", "defensive_contribution"), ("Clean sheets", "clean_sheets"), ("Expected goals conceded", "expected_goals_conceded"), ("Expected goal involvements", "expected_goal_involvements"), ("Bonus", "bonus")),
    "MID": (("Goals", "goals_scored"), ("Assists", "assists"), ("Expected goals", "expected_goals"), ("Expected assists", "expected_assists"), ("Defensive contributions", "defensive_contribution")),
    "FWD": (("Goals", "goals_scored"), ("Assists", "assists"), ("Expected goals", "expected_goals"), ("Expected goal involvements", "expected_goal_involvements"), ("Minutes", "minutes")),
}

def focus_metrics(player):
    raw = player.get("element", {})
    return [(label, number(raw.get(key)), 2 if key.startswith("expected_") else 0)
            for label, key in POSITION_METRICS.get(player.get("short_position"), ())]

def focus_speech(player, replacements, name_for, *, compact=False):
    name = name_for(player)
    lines = []
    change = player.get("price_change")
    if change is not None and change < 0:
        lines.append(f"{name} has fallen {abs(change)/10:.1f} million pounds in price this gameweek.")
    metrics = [(label.lower(), val, dec) for label,val,dec in focus_metrics(player) if val is not None]
    if not compact and metrics:
        lines.append(f"{name} has recorded " + ", ".join(f"{val:.{dec}f} {label}" for label,val,dec in metrics[:3]) + " this season.")
    for candidate in replacements:
        detail = f" at {candidate['price']:.1f} million pounds"
        if candidate.get("season_points") is not None:
            detail += f", with {candidate['season_points']:g} season points"
        lines.append(f"Consider {name_for(candidate)}{detail}.")
    if replacements:
        lines.append("Compare the upcoming fixtures and check your selling price before deciding.")
    return lines

def _fmt(value, decimals=0):
    return "—" if value is None else f"{value:,.{decimals}f}"


def _value(player):
    return (player["season_points"] / player["price"] if player.get("price")
            and player.get("season_points") is not None else None)


def _market_stats(player):
    return [dict(label=label, value=_fmt(value, decimals)) for label, value, decimals in (
        ("Season points",player.get("season_points"),0),
        ("Expected involvements / 90",player.get("xgi90"),2),
        ("Points / £1m",_value(player),1),
        ("Season minutes",player.get("season_minutes"),0),
        ("Starts",player.get("season_starts"),0))]


def _market_hero(player, assets, kicker):
    from .day1_hero_card import hero_mount
    photo, crest = assets.get(player["id"], ("", ""))
    price = player.get("price")
    owned = number((player.get("element") or {}).get("selected_by_percent"))
    pos_stats = ([dict(label=label, value=_fmt(value, decimals))
                  for label, value, decimals in focus_metrics(player)]
                 if kicker == "TRANSFER DILEMMA" else _market_stats(player))
    return hero_mount(dict(
        name=player["name"], club=player.get("club_name") or player.get("club"),
        position=player.get("position"), kicker=kicker, portrait=photo, crest=crest,
        price=f"£{price:.1f}m" if price is not None else None,
        ownership=f"{owned:g}%" if owned is not None and 0 <= owned <= 100 else None,
        fixtures=player.get("fixture_run"), weekly=player.get("hero_weekly"), stats=pos_stats),
        classes="vxh-market-identity")


def _bar(label, entries, decimals):
    maximum = max([1, *(v for _,v in entries if v is not None)])
    lines = "".join(
        f'<div class="vxh-market-series"><span>{escape(name)}</span><b>{_fmt(value, decimals)}</b>'
        f'<div class="decision-track"><i style="--width:{100*max(0,value or 0)/maximum:.2f}%"></i></div></div>'
        for name,value in entries)
    return f'<section class="vxh-market-group"><h3>{escape(label)}</h3>{lines}</section>'


def _market_line(p):
    from .day1_transfer_outlook import AVAILABILITY
    status = AVAILABILITY.get(p.get("status"), {"a":"available", "d":"doubtful"}.get(p.get("status"), "status unknown"))
    chance = p.get("chance")
    if chance is not None and 0 <= chance < 100:
        status += f" ({chance:g}%)"
    points = p.get("season_rank")
    eo = p.get("eo")
    return (f'<p class="vxh-market-summary"><b>{escape(p["name"])}</b> · '
            f'{"#"+str(points)+" overall" if points else "Rank unavailable"} · {escape(status)} · '
            f'Top 10K EO {_fmt(eo,1)}{"%" if eo is not None else ""}<br>'
            f'{p["in"]:,} in / {p["out"]:,} out · '
            f'{_fmt(p.get("goals"))} goals / {_fmt(p.get("assists"))} assists · '
            f'{_fmt(p.get("yellow_cards"))} yellows</p>')


def _feature_screen(player, assets, side, *, heading, kicker, bars, notes="", footer="Official FPL snapshot · Verify selling price and availability before moving."):
    from .day1_hero_card import READOUT
    return (f'<section hidden class="decision-screen vxh-market-screen" data-row="{side}-{player["id"]}">'
            f'<div class="decision-heading">{heading}</div>'
            f'{_market_hero(player, assets, kicker)}'
            f'<div class="vxh-market-evidence"><div class="vxh-market-chart">{bars}{notes}</div>{READOUT}</div>'
            f'<p class="decision-note">{footer}</p></section>')


def focus_screen(player, replacements, assets, side):
    rows = [player, *replacements]
    bars = _bar("Season points",[(p["name"],p.get("season_points")) for p in rows],0)
    bars += _bar("Points / £1m",[(p["name"],_value(p)) for p in rows],1)
    alternatives = " · ".join(
        f'{escape(p["name"])} (£{p["price"]:.1f}m)' for p in replacements) or "No verified alternatives"
    return _feature_screen(player,assets,side,heading="The transfer dilemma",kicker="TRANSFER DILEMMA",
                           bars=bars,notes=f'<p class="vxh-market-summary">Same-position alternatives: {alternatives}</p>'+_market_line(player))


def comparison_cards(board, assets, *, extra_transfers=()):
    from .day1_transfer_outlook import comparison_plan
    screens, seen = [], set()
    plan = comparison_plan(board)
    for side, _, player, opponent in [*plan,*extra_transfers]:
        key = (side,player["id"])
        if key in seen:
            continue
        seen.add(key)
        if side == "out" and player["id"] == (board.get("title_hook") or {}).get("player_id") and board.get("replacements"):
            screens.append(focus_screen(player, board["replacements"], assets, side))
            continue
        players = [player, opponent] if opponent else [player]
        heading = "Same-position alternatives" if opponent else "Player dilemma"
        if opponent and player.get("price") is not None and opponent.get("price") is not None:
            heading += f' · List-price difference £{abs(player["price"]-opponent["price"]):.1f}m'
        bars = "".join(_bar(label,[(p["name"], getter(p)) for p in players], decimals)
                       for label,getter,decimals in (
                           ("Season points", lambda p:p.get("season_points"),0),
                           ("Expected involvements / 90",lambda p:p.get("xgi90"),2),
                           ("Points / £1m",_value,1)))
        screens.append(_feature_screen(player,assets,side,heading=heading,kicker="TRANSFER WATCH",bars=bars,
                                       notes="".join(_market_line(p) for p in players)))
    for group, side, heading in (("risers","rise","Price rise watch"),("fallers","fall","Price fall watch")):
        for player in board.get(group, ()):
            bars = _bar("Official forecast · progress to threshold", [
                ("Current", abs(player["progress"]) if player.get("progress") is not None else None),
                ("Projected", abs(player["expected_progress"]) if player.get("expected_progress") is not None else None)],1)
            screens.append(_feature_screen(player,assets,side,heading=heading,kicker=heading.upper(),bars=bars,
                notes=_market_line(player),footer="Official FPL price signal · Not a confirmed price move."))
    return "".join(screens)
