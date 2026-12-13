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

def focus_screen(player, replacements, assets, side):
    portrait, crest = assets.get(player["id"], ("", ""))
    image = f'<img src="{escape(portrait, quote=True)}" alt="">' if portrait else ""
    badge = f'<img class="focus-crest" src="{escape(crest, quote=True)}" alt="">' if crest else ""
    price = "—" if player.get("price") is None else f"£{player['price']:.1f}m"
    def stat(label, value, decimals):
        return f'<div class="focus-stat"><span>{escape(label)}</span><b>{_fmt(value, decimals)}</b></div>'
    perf = "".join(stat(label, player.get(key), decimals) for label,key,decimals in (("Season points","season_points",0),("Recent form","form",1),("Season minutes","season_minutes",0)))
    stats = "".join(stat(label, value, decimals) for label,value,decimals in focus_metrics(player))
    def fixtures(row):
        return "".join(f'<span><small>GW {f["gw"]}</small><b>{escape(str(f["opponent"]))} ({escape(str(f["venue"]))})</b><strong class="decision-fdr" data-band="{escape(str(f["band"]))}">{escape(str(f["rating"]))}</strong></span>' for f in row.get("fixture_run", [])[:5]) or "<span>Fixtures unavailable</span>"
    cards = "".join(f'<article class="focus-alt"><h3>{escape(r["name"])}</h3><p>£{r["price"]:.1f}m · {_fmt(r.get("season_points"))} season points</p><div class="decision-fixtures">{fixtures(r)}</div></article>' for r in replacements) or '<p>No eligible same-position replacements in this snapshot.</p>'
    return f'''<section hidden class="decision-screen focus-screen" data-row="{side}-{player["id"]}"><div class="decision-heading">The transfer dilemma · {escape(player["name"])}</div><div class="focus-layout"><article class="focus-player" style="--club:{club_colour(player.get("club"))}">{badge}<div class="focus-image">{image}</div><h2>{escape(player["name"])}</h2><p>{escape(player["short_position"])} · {price}</p><p>{player["out"]:,} transfers out</p><div class="focus-perf">{perf}</div></article><div class="focus-analysis"><h3>Season evidence · {escape(player["short_position"])}</h3><div class="focus-stats">{stats}</div><h3>Next five gameweeks</h3><div class="decision-fixtures">{fixtures(player)}</div><h3>Same-position alternatives</h3>{cards}</div></div><p class="decision-note">Official FPL season totals and event movement · Not personal selling price · Forecast ratings may be unavailable.</p></section>'''


def _fmt(value, decimals=0):
    return "—" if value is None else f"{value:,.{decimals}f}"

def _value(player):
    points, price = player.get("season_points"), player.get("price")
    return points / price if points is not None and price is not None and price > 0 else None

def _card(player, assets, limits):
    photo, crest = assets.get(player["id"], ("", ""))
    rank = player.get("season_rank")
    tier = "elite" if rank is not None and rank <= 10 else "strong" if rank is not None and rank <= 30 else "standard"
    rank_text = f"#{rank} overall" if rank is not None else "Rank unavailable"
    image = f'<img src="{escape(photo,quote=True)}" alt="">' if photo else ""
    badge = f'<img class="decision-crest" src="{escape(crest,quote=True)}" alt="">' if crest else ""
    mins, starts = player.get("season_minutes"), player.get("season_starts")
    # Total minutes includes substitute appearances: never mislabel it as
    # average minutes per start without a per-start history.
    metrics = [("Season points",player.get("season_points"),0),
               ("Expected involvements / 90",player.get("xgi90"),2),
               ("Points / £1m",_value(player),1)]
    bars=[]
    for index,(label,val,dec) in enumerate(metrics):
        width = 100 * max(0, val) / limits[index] if val is not None and limits[index] > 0 else 0
        bars.append(f'<div class="decision-metric"><span>{label}</span><b>{_fmt(val,dec)}</b><div class="decision-track"><i style="--width:{min(100,width):.2f}%"></i></div></div>')
    fixtures = "".join(
        f'<span><small>GW {row["gw"]}</small><b>{escape(str(row["opponent"]))} ({row["venue"]})</b>'
        f'<strong class="decision-fdr" data-band="{row["band"]}">{row["rating"]}</strong></span>'
        for row in player.get("fixture_run", [])[:5]
    )
    status = player.get("status")
    chance = player.get("chance")
    availability = {"i":"Injured","s":"Suspended","u":"Unavailable","n":"Unavailable","d":"Doubtful"}.get(status,"Available" if status=="a" else "Status unknown")
    if chance is not None and 0 <= chance < 100:
        availability += f" · {chance:g}% chance"
    price = "£"+_fmt(player["price"],1)+"m" if player.get("price") is not None else "Price unavailable"
    eo = player.get("eo")
    eo_text = "—" if eo is None else f"{eo:.1f}%"
    return f'''<article class="decision-card {tier}" style="--club:{club_colour(player.get("club"))}">
      <div class="decision-person"><div class="decision-rank">{rank_text}</div>{image}{badge}</div>
      <div class="decision-data"><h2>{escape(player["name"])}</h2><div class="decision-meta">{escape(player["short_position"])} · Price {price} · EO% (Top 10K) {eo_text} · {escape(availability)}</div>
      <div class="decision-returns"><div><small>Minutes</small><b>{_fmt(mins)}</b></div><div><small>Starts</small><b>{_fmt(starts)}</b></div><div><small>Goals / assists</small><b>{_fmt(player.get("goals"))} / {_fmt(player.get("assists"))}</b></div></div>
      {''.join(bars)}<div class="decision-fixtures">{fixtures or '<span>Fixtures unavailable</span>'}</div>
      <div class="decision-transfers">Transfers in {player["in"]:,} · out {player["out"]:,} · yellow cards {_fmt(player.get("yellow_cards"))}</div></div></article>'''

def comparison_cards(board, assets):
    screens=[]
    # The same pairing and order used by the spoken editorial.
    from .day1_transfer_outlook import comparison_plan
    for side, _, player, opponent in comparison_plan(board):
        if side == "out" and player["id"] == (board.get("title_hook") or {}).get("player_id") and board.get("replacements"):
            screens.append(focus_screen(player, board["replacements"], assets, side))
            continue
        selected = [player] + ([opponent] if opponent else [])
        limits = [max([1]+[max(0,p.get(key) or 0) for p in selected]) for key in ("season_points","xgi90")]
        limits.append(max([1]+[max(0,_value(p) or 0) for p in selected]))
        delta=""
        if opponent and player.get("price") is not None and opponent.get("price") is not None:
            delta=f' · List-price difference £{abs(player["price"]-opponent["price"]):.1f}m'
        heading="Same-position alternatives" if opponent else "Player dilemma"
        cards="".join(_card(p, assets, limits) for p in selected)
        screens.append(f'<section hidden class="decision-screen" data-row="{side}-{player["id"]}"><div class="decision-heading">{heading}{delta}</div><div class="decision-pair {"single" if not opponent else ""}">{cards}</div><p class="decision-note">Official FPL snapshot · Bars share a scale within this comparison · Verify selling price and availability before moving.</p></section>')
    return "".join(screens)
