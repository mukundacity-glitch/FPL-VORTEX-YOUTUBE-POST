"""python3 -m vortex_hub.run day2_bsh [--manual calls.csv]   Writes outside the repository."""
import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import data, voices
from .select import TYPES


def build(name, *, now, get=voices.fetch, youtube_key="", manual_csv="", pause=0.25):
    settings, metrics = data.load_json("settings.json"), data.load_json("metrics.json")
    spec = data.load_json(f"content/{name}.json")
    fpl = settings["fpl_url"]
    boot = get(fpl + "bootstrap-static/")
    upcoming = next(e for e in boot["events"] if e["is_next"])
    locked = next(e for e in boot["events"] if e["is_current"])
    gw = upcoming["id"]
    tables, receipt = data.forecast(settings, gw, upcoming["deadline_time"], get)
    rows = data.players(settings, boot, tables, gw, now)
    said, moved = {}, {}
    if "voices" in spec:
        config = spec["voices"]
        said = voices.opinions(config, boot["elements"], gw, data.instant(locked["deadline_time"]),
                               youtube_key=youtube_key, manual_csv=manual_csv, get=get)
        moved = voices.top_managers(config["manager_count"], locked["id"], fpl, get=get, pause=pause)
    lists = TYPES[spec["type"]](rows, spec, metrics, (said, moved), settings["why"])
    public = {"content": name, "gameweek": gw, "deadline": upcoming["deadline_time"],
              "forecast_calculated_at": receipt["calculated_at"], "fpl_checked_at": now.isoformat(), "lists": lists}
    audit = {"opinion_voices": len(said), "opinion_kinds": dict(Counter(v.split(":")[0] for v in said)),
             "top_managers": len(moved), "price_lines": any(r["price_signal"] for r in rows)}
    return public, audit, settings


def main():
    args = argparse.ArgumentParser()
    args.add_argument("content", choices=sorted(p.stem for p in (data.HERE / "content").glob("*.json")))
    args.add_argument("--manual", default="", help="CSV of calls you collected: voice,player,action")
    args = args.parse_args()
    public, audit, settings = build(args.content, now=datetime.now(timezone.utc), manual_csv=args.manual,
                                    youtube_key=os.environ.get("YOUTUBE_API_KEY", ""))
    out = Path(settings["output_dir"]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.content}.json").write_text(json.dumps(public, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / f"{args.content}.private.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"GW{public['gameweek']}: {audit['opinion_voices']} outside opinions, {audit['top_managers']} top managers, "
          f"price lines {'on' if audit['price_lines'] else 'off'}")
    for title, group in public["lists"].items():
        print(f"{title} ({len(group)}):", ", ".join(r["name"] for r in group))
    print("Saved to", out)


if __name__ == "__main__":
    main()
