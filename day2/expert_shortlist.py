"""Private Day 2 editorial shortlist. Expert calls are not forecast inputs."""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import urlparse

from day2.data import MAX_AGE

SECTIONS = ("buy", "hold", "sell", "avoid")
ACTIONS = {*SECTIONS, "withdraw"}
MIN_ROSTER = 100
TOP_PER_SECTION = 10
FLAGS = {"yes", "no"}
ROSTER_COLS = ("expert_id", "display_name", "verified", "profile_urls")
CALL_COLS = ("season", "gameweek", "expert_id", "player_id", "action", "conviction",
             "condition", "source_url", "source_locator", "published_at", "observed_at", "reviewed")
ANALYSIS = {
    "buy": ("Check minutes and role", "Compare affordable options for GW+1 and the next five",
            "Name the reason to buy now and what would change it"),
    "hold": ("Check the last five actual appearances and availability",
             "Separate one awkward fixture from the rest of the run",
             "Name when to start, bench, or revisit the transfer"),
    "sell": ("Explain what changed", "Name an affordable replacement and compare projected gain",
             "Account for the transfer cost and the option to hold"),
    "avoid": ("Explain the price, role or minutes risk", "Name the condition that would change the call",
              "Do not tell current owners to sell unless the separate sell case holds"),
}


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Use a timezone-aware ISO 8601 timestamp")
    return dt.astimezone(timezone.utc)


def https(value):
    parsed = urlparse(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or any(c.isspace() for c in value) or not parsed.path.strip("/")):
        raise ValueError("Use a direct public HTTPS source URL")
    return parsed


def profile_key(value):
    parsed = https(value)
    host = parsed.hostname.removeprefix("www.")
    host = "x.com" if host == "twitter.com" else host
    return (host, parsed.path.rstrip("/").casefold())


def check_source(value, locator, profiles):
    parsed = https(value)
    host = parsed.hostname.removeprefix("www.")
    path = parsed.path
    if host in {"x.com", "twitter.com"}:
        post = re.fullmatch(r"/([A-Za-z0-9_]+)/status/[0-9]+/?", path)
        if not post:
            raise ValueError("X evidence must link to the actual post")
        if ("x.com", "/" + post[1].casefold()) not in profiles:
            raise ValueError("X evidence author does not match the expert's verified profile")
    if host in {"youtube.com", "m.youtube.com", "youtu.be"}:
        if not (host == "youtu.be" or (path == "/watch" and "v=" in parsed.query)
                or path.startswith(("/live/", "/shorts/"))):
            raise ValueError("YouTube evidence must link to the actual video")
        if not re.fullmatch(r"\d{1,3}:\d{2}(?::\d{2})?", locator):
            raise ValueError("A video call must include a timecode")
    elif not locator:
        raise ValueError("Add a post, section, or episode locator")


def rows(path, columns):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        if len(headers) != len(columns) or set(headers) != set(columns):
            raise ValueError(f"{Path(path).name}: unexpected CSV columns")
        for line, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"{Path(path).name}:{line}: malformed CSV row")
            yield line, {k: v.strip() for k, v in row.items()}


def roster_from_csv(path):
    roster, seen_profiles = {}, set()
    for line, row in rows(path, ROSTER_COLS):
        key = row["expert_id"]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,63}", key) or key in roster
                or not row["display_name"] or row["verified"] not in FLAGS):
            raise ValueError(f"Roster line {line}: invalid or duplicate expert")
        profiles = {profile_key(url) for url in row["profile_urls"].split("|") if url}
        if not profiles or profiles & seen_profiles:
            raise ValueError(f"Roster line {line}: missing or shared primary identity")
        seen_profiles |= profiles
        roster[key] = {"name": row["display_name"], "verified": row["verified"] == "yes",
                       "profiles": sorted(profiles)}
    return roster


def read_edition(directory, *, now):
    root = Path(directory)
    manifest = json.loads((root / "data_manifest.json").read_text(encoding="utf-8"))
    for name in ("generated_at", "source_snapshot_at"):
        if not 0 <= (now - timestamp(manifest[name])).total_seconds() <= MAX_AGE:
            raise ValueError(f"MY-FPL-DATA {name} is stale or future-dated")
    deadline = timestamp(manifest["target_deadline"])
    if now >= deadline or not re.fullmatch(r"[a-f0-9]{40}", manifest["hub_revision"]):
        raise ValueError("MY-FPL-DATA edition has expired or is not pinned")
    if manifest["embedded_forecast_admitted"] is not False:
        raise ValueError("An unapproved embedded forecast cannot enter editorial intake")
    raw = (root / "bootstrap.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["files"]["bootstrap"]:
        raise ValueError("MY-FPL-DATA bootstrap checksum mismatch")
    boot = json.loads(raw)
    teams = {t["id"]: t["short_name"] for t in boot["teams"]}
    players = {p["id"]: {"name": " ".join((p["first_name"], p["second_name"])),
                          "club": teams[p["team"]], "price_m": p["now_cost"] / 10,
                          "position_id": p["element_type"]} for p in boot["elements"]}
    if not players or len(players) != len(boot["elements"]):
        raise ValueError("Missing or duplicate canonical players")
    return manifest, players, deadline


def build_shortlist(roster_path, calls_path, data_path, *, now=None):
    now = now or datetime.now(timezone.utc)
    manifest, players, deadline = read_edition(data_path, now=now)
    roster = roster_from_csv(roster_path)
    target = manifest["next_gameweek"]
    latest, ignored = {}, Counter()
    for line, r in rows(calls_path, CALL_COLS):
        if r["season"].replace("–", "-") != manifest["season"].replace("–", "-") or r["gameweek"] != str(target):
            ignored["different_edition"] += 1
            continue
        if r["reviewed"] not in FLAGS:
            raise ValueError(f"Call line {line}: reviewed must be yes or no")
        if r["reviewed"] == "no":
            ignored["unreviewed"] += 1
            continue
        try:
            pid = int(r["player_id"])
            expert = roster.get(r["expert_id"])
            if not expert or not expert["verified"] or pid not in players:
                raise ValueError("unknown/unverified expert or canonical player")
            if r["action"] not in ACTIONS or r["conviction"] not in {"firm", "conditional"}:
                raise ValueError("unsupported action or conviction")
            if (r["conviction"] == "conditional") != bool(r["condition"]):
                raise ValueError("conditional calls need an explicit condition; firm calls cannot have one")
            if r["action"] == "withdraw" and r["conviction"] != "firm":
                raise ValueError("a withdrawal must be firm")
            check_source(r["source_url"], r["source_locator"], expert["profiles"])
            published, observed = timestamp(r["published_at"]), timestamp(r["observed_at"])
            if published > observed:
                raise ValueError("observed_at cannot precede published_at")
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Call line {line}: {exc}") from exc
        if observed > now or observed >= deadline or published >= deadline:
            ignored["after_cutoff"] += 1
            continue
        key = (r["expert_id"], pid)
        r["player_id"] = pid
        previous = latest.get(key)
        if previous and previous[0] == published:
            old = previous[1]
            if any(old[k] != r[k] for k in ("action", "conviction", "condition")):
                raise ValueError(f"Call line {line}: conflicting calls at the same instant")
            ignored["duplicate"] += 1
            if (r["source_url"], r["source_locator"]) >= (old["source_url"], old["source_locator"]):
                continue
        elif previous and previous[0] > published:
            ignored["superseded"] += 1
            continue
        elif previous:
            ignored["superseded"] += 1
        latest[key] = (published, r)
    by_player = defaultdict(list)
    active = set()
    for _, call in latest.values():
        if call["action"] == "withdraw":
            ignored["withdrawn"] += 1
            continue
        active.add(call["expert_id"])
        by_player[call["player_id"]].append(call)

    sections = {a: [] for a in SECTIONS}
    evidence = {}
    for pid, calls in sorted(by_player.items()):
        counts = Counter(r["action"] for r in calls)
        evidence[str(pid)] = sorted(calls, key=lambda r: r["expert_id"])
        contested = ((counts["buy"] > 0 and (counts["sell"] > 0 or counts["avoid"] > 0))
                     or (counts["hold"] > 0 and counts["sell"] > 0))
        for action in SECTIONS:
            matching = [r for r in calls if r["action"] == action]
            if not matching:
                continue
            firm = sum(r["conviction"] == "firm" for r in matching)
            sections[action].append({"player_id": pid, **players[pid],
                                     "support": len(matching), "firm": firm,
                                     "conditional": len(matching) - firm,
                                     "experts_with_a_call": len(calls),
                                     "split": dict(sorted(counts.items())), "contested": contested,
                                     "sparse_evidence": len(matching) < 3})
    for candidates in sections.values():
        candidates.sort(key=lambda row: (-row["support"], -row["firm"], row["player_id"]))
        del candidates[TOP_PER_SECTION:]
    count = sum(e["verified"] for e in roster.values())
    return {
        "schema_version": 1, "kind": "day2_expert_shortlist", "draft_only": True,
        "season": manifest["season"], "gameweek": target,
        "hub_revision": manifest["hub_revision"], "hub_source_snapshot_at": manifest["source_snapshot_at"],
        "deadline_utc": deadline.isoformat(), "sampled_at": now.isoformat(),
        "tracked_experts": len(roster), "verified_experts": count, "active_experts": len(active),
        "roster_target": MIN_ROSTER, "roster_target_met": count >= MIN_ROSTER,
        "section_limit": TOP_PER_SECTION, "skipped_records": dict(sorted(ignored.items())),
        "sections": sections, "source_audit": evidence,
    }


def decision_brief(shortlist, buy_cards=None, hold_cards=None, sell_cards=None, avoid_cards=None):
    """Private Day 2 script input, not narration or a publishing payload."""
    if shortlist.get("kind") != "day2_expert_shortlist" or shortlist.get("draft_only") is not True:
        raise ValueError("Expected a private Day 2 expert shortlist")
    section_cards = {"buy": buy_cards or {}, "hold": hold_cards or {},
                     "sell": sell_cards or {}, "avoid": avoid_cards or {}}
    plans = {}
    for section in SECTIONS:
        plans[section] = [
            {"rank": rank, "player_id": p["player_id"], "name": p["name"], "club": p["club"],
             "price_m": p["price_m"], "position_id": p["position_id"], "contested": p["contested"],
             "sparse_evidence": p["sparse_evidence"],
             "evidence_to_check": list(ANALYSIS[section]), "vortex_verdict": None,
             "analysis_status": "needs_approved_vortex_forecast",
             **section_cards.get(section, {}).get(p["player_id"], {})}
            for rank, p in enumerate(shortlist["sections"].get(section, []), 1)
        ]
    return {"schema_version": 1, "kind": "day2_editorial_brief", "draft_only": True,
            "forecast_ready": False, "can_publish": False,
            "private_audit_digest": hashlib.sha256(
                json.dumps(shortlist, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "season": shortlist["season"], "gameweek": shortlist["gameweek"],
            "deadline_utc": shortlist["deadline_utc"], "hub_revision": shortlist["hub_revision"],
            "verified_experts": shortlist["verified_experts"], "active_experts": shortlist["active_experts"],
            "roster_target_met": shortlist["roster_target_met"], "display_last_appearances": 5,
            "sections": plans}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, required=True)
    parser.add_argument("--calls", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True, help="Verified output of python -m day2.data")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build_shortlist(args.roster, args.calls, args.input)
        from day2.avoid_evidence import avoid_cards, avoid_script
        from day2.buy_evidence import build_player_evidence, buy_cards_from_profiles, buy_script
        from day2.hold_evidence import hold_cards_from_profiles, hold_script
        from day2.sell_evidence import sell_cards_from_profiles, sell_script
        manifest, _, _ = read_edition(args.input, now=timestamp(result["sampled_at"]))
        if (manifest["hub_revision"] != result["hub_revision"]
                or manifest["source_snapshot_at"] != result["hub_source_snapshot_at"]
                or manifest["next_gameweek"] != result["gameweek"]):
            raise ValueError("MY-FPL-DATA edition changed during editorial generation")
        buy_ids = [p["player_id"] for p in result["sections"]["buy"]]
        hold_ids = [p["player_id"] for p in result["sections"]["hold"]]
        sell_ids = [p["player_id"] for p in result["sections"]["sell"]]
        avoid_ids = [p["player_id"] for p in result["sections"]["avoid"]]
        profiles = build_player_evidence(args.input, manifest, buy_ids + hold_ids + sell_ids + avoid_ids)
        brief = decision_brief(result,
                               buy_cards=buy_cards_from_profiles({i: profiles[i] for i in buy_ids}),
                               hold_cards=hold_cards_from_profiles({i: profiles[i] for i in hold_ids}),
                               sell_cards=sell_cards_from_profiles(result["sections"]["sell"],
                                                                   result["sections"]["buy"], profiles),
                               avoid_cards=avoid_cards({i: profiles[i] for i in avoid_ids}))
        write_json(args.out / "editorial-brief.json", brief)
        write_json(args.out / "expert-audit.private.json", result)
        (args.out / "buy-narration.private.md").write_text(buy_script(brief), encoding="utf-8")
        (args.out / "hold-narration.private.md").write_text(hold_script(brief), encoding="utf-8")
        (args.out / "sell-narration.private.md").write_text(sell_script(brief), encoding="utf-8")
        (args.out / "avoid-narration.private.md").write_text(avoid_script(brief), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Day 2 shortlist refused: {exc}\n")
    print(f"GW{result['gameweek']}: {result['verified_experts']} verified in roster; "
          f"{result['active_experts']} with valid calls. Private draft only.")


if __name__ == "__main__":
    main()
