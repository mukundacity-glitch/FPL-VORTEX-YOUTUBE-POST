"""Non-publishing foundation CLI. Output must be outside the public checkout."""
import argparse
from pathlib import Path

from .snapshot import refresh, save_immutable


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--gameweek", type=int, action="append", default=[])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if args.output.resolve().is_relative_to(root):
        parser.error("Store data outside the repository checkout")
    from vortex.day1_preflight import fetch_json
    snapshot = refresh(fetch_json, gameweeks=args.gameweek).require_fresh()
    print(save_immutable(snapshot, args.output))


if __name__ == "__main__":
    main()
