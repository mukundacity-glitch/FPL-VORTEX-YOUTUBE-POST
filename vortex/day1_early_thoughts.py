"""Presentation-only, snapshot-driven player comparison cards.

No forecast calculations, player names, season, deadlines or verdicts are baked in.
Points ranks use competition ranking, and price differences are list-price
differences rather than asserted personal selling proceeds.
"""
from html import escape
from .day1_club_palette import club_colour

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
