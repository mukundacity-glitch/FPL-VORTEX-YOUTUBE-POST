"""One table of players for any content: forecasts from the data hub, market and results from FPL."""
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

from vortex.day1_price_watch import _clock, _row

HERE = Path(__file__).parent


def load_json(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def instant(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def forecast(settings, gw, deadline, get):
    """Refuse a forecast that is corrupt or made for another deadline."""
    base = settings["forecast_url"]
    raw = get(base + settings["forecast_file"], raw=True)
    receipt = get(base + settings["receipt_file"])
    body = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    if receipt["forecast_sha256"] not in (hashlib.sha256(raw).hexdigest(), hashlib.sha256(body).hexdigest()):
        raise SystemExit("Forecast checksum does not match its receipt")
    if instant(receipt["target_deadline"]) != instant(deadline):
        raise SystemExit("Forecast is for a different deadline; refresh MY-FPL-DATA first")
    tables = json.loads(body)["tables"]
    if not any(r["gameweek"] == gw for r in tables["player_gameweek"]):
        raise SystemExit(f"Forecast has no Gameweek {gw}")
    return tables, receipt


def _average(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _price_text(words, level):
    if level is None:
        return None
    strong = words["strong_level"]
    return words["rise" if level >= strong else "fall" if level <= -strong else "none"]


def players(settings, boot, tables, gw, now):
    names, matches = {}, {}
    for r in tables["player_fixture"]:
        names[r["team_id"]] = r["team_name"]
        matches.setdefault(r["player_id"], {}).setdefault(r["gameweek"], []).append(r)
    games = {f["fixture_id"]: f for f in tables["team_fixture"]}
    weeks = {r["player_id"]: r for r in tables["player_gameweek"] if r["gameweek"] == gw}
    horizon = {r["player_id"]: r for r in tables["player_horizon"]}
    keepers = {}
    for r in tables["player_gameweek"]:
        if r["gameweek"] == gw and r["position"] == "GK" and r.get("fixture_count"):
            keepers[r["team_id"]] = keepers.get(r["team_id"], 0) + r["expected_minutes"]
    # A club that plays with no projected keeper means the forecast is wrong for that club.
    no_keeper = {team for team, minutes in keepers.items() if minutes < settings["min_keeper_minutes"]}
    price_deadline, _, fresh = _clock(boot, now)
    clubs = {t["id"]: t["short_name"] for t in boot["teams"]}
    out = []
    for p in boot["elements"]:
        pid = p["id"]
        week, long = weeks.get(pid), horizon.get(pid)
        if not week or not long or long.get("next_5_xpts") is None or week.get("expected_minutes") is None:
            continue
        position = settings["positions"].get(str(p["element_type"]))
        if not position:
            continue
        attacking = position in ("MID", "FWD")
        labels, run = [], []
        for number in sorted(n for n in matches.get(pid, {}) if n >= gw)[:settings["fixtures_shown"]]:
            run.append((number, sum(m["fixture_expected_points"] for m in matches[pid][number])))
            for m in matches[pid][number]:
                game = games[m["fixture_id"]]
                side = "home" if game["home_team_id"] == m["team_id"] else "away"
                level = game[("attack_fdr_" if attacking else "defence_fdr_") + side]
                labels.append(f"{names.get(m['opponent_team_id'], 'unknown')} {side} {level:.1f}")
        this_week = matches.get(pid, {}).get(gw, [])
        price = _row(p, clubs, price_deadline) if price_deadline and fresh else None
        signal = price["likelihood"] if price else None
        xg, xa = float(week.get("expected_goals") or 0), float(week.get("expected_assists") or 0)
        form = p.get("form")
        out.append(dict(
            id=pid, name=p["web_name"], club=names.get(week["team_id"], clubs.get(p["team"])), position=position,
            price=p["now_cost"] / 10, status=p["status"], chance=p.get("chance_of_playing_next_round"),
            ownership=float(p["selected_by_percent"]),
            net_transfers=p["transfers_in_event"] - p["transfers_out_event"],
            last_points=p.get("event_points"), form=None if form in (None, "") else float(form),
            price_signal=_price_text(settings["price"], signal),
            price_level=signal,
            xg=xg, xa=xa, xgi=xg + xa, gw_points=float(week["gameweek_expected_points"]),
            next5=float(long["next_5_xpts"]),
            minutes=float(week["expected_minutes"]) / max(1, week.get("fixture_count") or 1),
            news=(p.get("news") or "").strip(), run=run,
            no_keeper=(position == "GK" and week["team_id"] in no_keeper),
            clean_sheet=_average([m.get("player_clean_sheet_probability") for m in this_week]),
            fixtures=", ".join(labels) or None))
    return out


def checks(row, keys, spec, metrics):
    """Card rows in configured order. A missing value leaves no line behind."""
    out = []
    for key in keys:
        value = row.get(key)
        if value is not None:
            out.append({"key": key, "label": metrics[key]["label"], "value": value,
                        "text": metrics[key]["text"].format(value=value)})
    return out[:spec["max_checks"]]
