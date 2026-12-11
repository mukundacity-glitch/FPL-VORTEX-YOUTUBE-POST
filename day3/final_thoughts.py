"""Build the Day 3 episode from the notebook's released decision model."""
from collections import Counter
from dataclasses import dataclass
import math

from day3.plan_validation import SQUAD_POSITIONS

MAX_SECONDS = 720
CHAPTERS = (
    "Opening verdict", "Team news", "Sell, hold, or wait", "Transfer dilemmas",
    "Captaincy", "Start and bench", "My final team and next move",
)


@dataclass(frozen=True)
class Chapter:
    title: str
    rows: tuple[str, ...]
    narration: str
    concise: str


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def official_inputs(bootstrap, fixtures, gameweek, player_ids):
    """Seal the underlying values for every displayed player and fixture."""
    keys = ("id", "team", "web_name", "status", "news", "news_added", "chance_of_playing_next_round",
            "now_cost", "yellow_cards", "ep_next", "selected_by_percent")
    players = sorted(([row.get(key) for key in keys] for row in bootstrap["elements"]
                      if row["id"] in player_ids), key=lambda row: row[0])
    schedule = sorted(([row.get(key) for key in ("id", "event", "kickoff_time", "team_h", "team_a",
                       "team_h_difficulty", "team_a_difficulty")] for row in fixtures
                       if row.get("event") in (gameweek, gameweek + 1)), key=lambda row: row[0])
    return {"players": players, "fixtures": schedule}


def build_episode(snapshot, model, *, plan, chip=None, moves=(), rank=None, club_sources=()):
    gw = snapshot["next_gw"]
    bootstrap, fixtures = snapshot["_bootstrap"], snapshot["_short_fixtures"]
    official = {row["id"]: row for row in bootstrap["elements"]}
    clubs = {row["id"]: row["name"] for row in bootstrap["teams"]}
    watched = set()

    def name(pid):
        watched.add(int(pid))
        return official[int(pid)]["web_name"]

    def opposition(pid, event):
        team = official[int(pid)]["team"]
        opponents = [clubs[row["team_a"] if row["team_h"] == team else row["team_h"]]
                     for row in fixtures if row.get("event") == event and row.get("kickoff_time")
                     and team in (row["team_a"], row["team_h"])]
        return " / ".join(opponents) or "Blank"

    def xp(row):
        value = number(row.get("final_gameweek_xpts"))
        return f"{value:.1f} xPts" if value is not None else "xPts unavailable"

    bank, free = number(model.get("bank")), number(model.get("free_transfers"))
    hit = 4 * max(0, len(moves) - int(free)) if free is not None else None
    if plan == "ROLL":
        verdict = "Roll the transfer"
        plan_speech = "I'm rolling my transfer this week."
    elif plan == "TRANSFER":
        verdict = f"Make {len(moves)} transfer{'s' if len(moves) != 1 else ''}"
        if not moves or hit is None:
            raise ValueError("A transfer episode requires verified moves and free transfers")
        plan_speech = f"My plan is to make {len(moves)} transfers with a {hit} point hit."
    elif plan == "NEITHER" and chip:
        verdict = f"{chip} planned"
        plan_speech = f"I'm planning the {chip}, subject to deadline checks."
    else:
        raise ValueError("Final Thoughts requires a validated plan")

    squad = [*model.get("recommended_lineup", []), *model.get("bench_order", [])]
    starters = model.get("recommended_lineup", [])
    bench = sorted(model.get("bench_order", []), key=lambda row: row["bench_order"])
    if squad:
        ids = [int(row["player_id"]) for row in squad]
        positions = Counter(row["position"] for row in squad)
        starting = Counter(row["position"] for row in starters)
        if (len(set(ids)) != 15 or len(ids) != 15 or positions != SQUAD_POSITIONS or len(starters) != 11
                or len(bench) != 4 or starting["GK"] != 1
                or any(starting[pos] < minimum for pos, minimum in (("DEF", 3), ("MID", 2), ("FWD", 1)))
                or max(Counter(official[pid]["team"] for pid in ids).values()) > 3):
            raise ValueError("Final Thoughts received an illegal XI or squad")
    starter_ids = {int(row["player_id"]) for row in starters}
    ranked = [row for row in model.get("captain_rankings", [])
              if int(row["player_id"]) in starter_ids
              and number(row.get("final_gameweek_xpts")) is not None
              and opposition(row["player_id"], gw) != "Blank"][:5]
    headline = (f"{name(ranked[0]['player_id'])} · {xp(ranked[0])}" if ranked else "Captaincy data unavailable")
    headline_voice = (f"{name(ranked[0]['player_id'])} leads my captain ranking at "
                      f"{float(ranked[0]['final_gameweek_xpts']):.1f} projected points."
                      if ranked else "My verified captain projection is unavailable.")

    news, news_names = [], []
    for row in squad:
        pid = int(row["player_id"])
        player = official[pid]
        if player.get("status") in ("a", None) and not player.get("news"):
            continue
        note = player.get("news") or "Official FPL availability flag"
        chance = number(player.get("chance_of_playing_next_round"))
        suffix = f" ({int(chance)}% FPL chance)" if chance is not None else ""
        news_names.append(name(pid))
        news.append(f"{news_names[-1]}{suffix} · {note}")
    news.extend(club_sources)

    verdicts, sell_names = [], []
    for row in model.get("sell_candidates", []):
        pid = row["player_id"]
        gain = number(row.get("gain_next_5"))
        label = row["verdict"].title() if model.get("actionable") and plan != "NEITHER" else "Wait"
        reason = f"{gain:+.1f} projected points over five GWs" if gain is not None else "No verified upgrade"
        verdicts.append(f"{name(pid)} · {label} · {reason}")
        if label == "Sell":
            sell_names.append(name(pid))

    comparisons = []
    first_move = None
    compared = set()
    pool = {int(row["player_id"]): row for row in model.get("player_pool", [])}
    for row in model.get("transfer_shortlist", []):
        outgoing, incoming = int(row["out_player_id"]), int(row["in_player_id"])
        cost, utility, gain = (number(row.get(key)) for key in
                               ("in_price", "risk_adjusted_utility", "gain_next_5"))
        if outgoing in compared or None in (cost, gain):
            continue
        compared.add(outgoing)
        minutes = number(pool.get(incoming, {}).get("current_gw_expected_minutes"))
        label = "Move" if model.get("actionable") and plan != "NEITHER" and utility is not None and utility > 0 else "Wait"
        minute_text = f" · {minutes:.0f} est. min" if minutes is not None else ""
        if first_move is None:
            first_move = (name(outgoing), name(incoming), label)
        comparisons.append(f"{name(outgoing)} → {name(incoming)} · £{cost:.1f}m · {opposition(incoming, gw)}"
                           f"{minute_text} · {gain:+.1f} xPts over five GWs · {label}")
        if len(comparisons) == 6:
            break

    captain_rows = [f"{index}. {name(row['player_id'])} · {xp(row)} · {opposition(row['player_id'], gw)}"
                    + (" · Captain" if index == 1 else " · Vice-captain" if index == 2 else "")
                    for index, row in enumerate(ranked, 1)]
    if ranked:
        team = official[int(ranked[0]["player_id"])]["team"]
        market = {int(row["fixture_id"]): row for row in model.get("market", [])
                  if number(row.get("fixture_id")) is not None}
        for fixture in fixtures:
            if fixture.get("event") != gw or fixture["id"] not in market:
                continue
            side = "home" if fixture["team_h"] == team else "away" if fixture["team_a"] == team else None
            if side:
                chance = number(market[fixture["id"]].get(f"market_{side}_win_probability"))
                if chance is not None and 0 <= chance <= 1:
                    other = fixture["team_a"] if side == "home" else fixture["team_h"]
                    captain_rows.append(f"Market estimate · {clubs[team]} win vs {clubs[other]} · {chance:.0%}")
    lineup = [f"{row['position']} · {name(row['player_id'])} · {xp(row)}" for row in starters]
    reserves = [f"Bench {row['bench_order']} · {name(row['player_id'])} · {xp(row)}" for row in bench]
    if squad and not model.get("squad_state_fresh"):
        lineup.insert(0, "Provisional XI from the last visible squad")
    account = [verdict, f"Rank {rank:,}" if rank else "Rank unavailable",
               f"£{bank:.1f}m in the bank" if bank is not None else "Bank unavailable",
               f"{int(free)} free transfers" if free is not None else "Free transfers unavailable"]
    if not model.get("squad_state_fresh") and (bank is not None or free is not None):
        account.append("Bank and transfer allowance from last visible squad")
    if starters:
        account.append("Formation " + "-".join(str(starting[pos]) for pos in ("DEF", "MID", "FWD")))
    if plan in ("ROLL", "TRANSFER") and free is not None and gw < 38:
        account.append(f"GW{gw + 1} · {min(5, max(0, int(free) - len(moves)) + 1)} projected free transfers")
    if moves:
        account += [f"{name(outgoing)} → {name(incoming)}" for outgoing, incoming in moves]
        account.append(f"{hit} point hit")
    if plan != "NEITHER":
        account.append("No chip planned this week")
    for row in squad:
        pid = int(row["player_id"])
        cards = official[pid].get("yellow_cards")
        if type(cards) is int and cards >= 4:
            account.append(f"Card watch · {name(pid)} · {cards} yellows")
    if ranked and gw < 38:
        pid = ranked[0]["player_id"]
        account.append(f"Next fixture · {name(pid)} · {opposition(pid, gw + 1)}")

    def chapter(i, rows, speech, concise=None):
        return Chapter(CHAPTERS[i], tuple(rows or ["No verified update available"]), speech, concise or speech)

    news_voice = ("Keep an eye on " + " and ".join(news_names[:2]) + ". The full availability updates are on screen."
                  if news_names else "I don't have a verified team news change for this squad.")
    sell_voice = ("The strongest model sell call is " + sell_names[0] + ". The board shows every current squad verdict."
                  if sell_names else "The board shows where I'd hold or wait for stronger evidence.")
    transfer_voice = (f"The first comparison is {first_move[0]} to {first_move[1]}. My model verdict is {first_move[2].lower()}."
                      if first_move else "I don't have enough verified information to recommend a move.")
    bench_voice = (f"{name(bench[0]['player_id'])} is first on my bench. The full starting eleven and bench order are on screen."
                   if bench else "My starting eleven and bench order are unavailable.")
    team_voice = f"{plan_speech} What's your deadline decision?"
    if free is not None and gw < 38:
        next_free = min(5, max(0, int(free) - len(moves)) + 1) if plan != "NEITHER" else None
        if next_free is not None:
            team_voice = f"{plan_speech} That projects {next_free} free transfers next Gameweek. What's your deadline decision?"

    chapters = (
        chapter(0, [verdict, headline], f"{plan_speech} {headline_voice} Here are my final thoughts for Gameweek {gw}.",
                f"{plan_speech} {headline_voice}"),
        chapter(1, news, news_voice, "Here are the verified availability updates."),
        chapter(2, verdicts, sell_voice, "Here is the complete sell, hold, or wait board."),
        chapter(3, comparisons, transfer_voice + " The board includes prices, fixtures and estimated returns."
                if first_move else transfer_voice, transfer_voice),
        chapter(4, captain_rows, headline_voice + (" The board also shows my vice-captain." if len(ranked) > 1 else ""),
                headline_voice),
        chapter(5, lineup + reserves, bench_voice, "Here are my starts, sits and bench order."),
        chapter(6, account + lineup, team_voice, f"{plan_speech} What's your deadline decision?"),
    )
    return chapters, watched


def notebook_model(namespace, plan, manual_moves=None):
    """Adapt the existing Phase 11 outputs and recalculate the XI after selected moves."""
    model = dict(namespace["PHASE11_RESEARCH_DECISIONS"])
    pool = namespace["phase11_player_decision_pool"]
    model["player_pool"] = pool.to_dict("records")
    market = namespace.get("market_odds_benchmark")
    if market is not None:
        model["market"] = market.to_dict("records")
    if plan != "TRANSFER":
        return model, []
    if not model.get("upstream_phase10_released") or number(model.get("free_transfers")) is None:
        raise ValueError("Transfer plan requires a released model and a known transfer allowance")
    if manual_moves is None:
        if candidate := model.get("best_free_transfer"):
            manual_moves = [(candidate["out_player_id"], candidate["in_player_id"])]
        elif pair := model.get("best_minus4_hit"):
            manual_moves = [(pair[f"out_{i}_id"], pair[f"in_{i}_id"]) for i in (1, 2)]
        else:
            raise ValueError("No positive, verified automatic transfer; select ROLL or supply manual moves")
    import pandas as pd

    if not model.get("squad_state_fresh"):
        raise ValueError("Transfer plan requires a fresh pre-deadline squad")
    squad = namespace["phase11_current_squad_state"].set_index("player_id", drop=False)
    incoming_pool = pool.set_index("player_id", drop=False)
    bank = number(model.get("bank"))
    if bank is None:
        raise ValueError("Transfer plan requires a verified bank")
    for out_id, in_id in manual_moves:
        if out_id not in squad.index or in_id in squad.index or in_id not in incoming_pool.index:
            raise ValueError("Transfer plan contains a player outside the permitted squad or pool")
        outgoing, incoming = squad.loc[out_id], incoming_pool.loc[in_id]
        sell, buy = number(outgoing["selling_price"]), number(incoming["price"])
        if outgoing["position"] != incoming["position"] or None in (sell, buy):
            raise ValueError("Transfer plan violates position or verified price constraints")
        bank += sell - buy
    if bank < -1e-6:
        raise ValueError("Transfer plan exceeds the verified budget")
    out_ids, in_ids = zip(*manual_moves)
    final = pd.concat([squad.drop(list(out_ids)), incoming_pool.loc[list(in_ids)]])
    xi, bench = namespace["_vx_phase11_best_lineup"](final, "final_gameweek_xpts")
    bench = bench.assign(keeper=bench["position"].eq("GK")).sort_values(
        ["keeper", "final_gameweek_xpts"], ascending=[True, False],
    ).drop(columns="keeper").assign(bench_order=range(1, len(bench) + 1))
    model.update(
        bank=max(0, round(bank, 2)), recommended_lineup=xi.to_dict("records"),
        bench_order=bench.to_dict("records"),
        captain_rankings=xi.sort_values("final_gameweek_xpts", ascending=False).to_dict("records"),
    )
    return model, manual_moves
