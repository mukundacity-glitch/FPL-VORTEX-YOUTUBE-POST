"""Required Day 1 synthesis policy from the digest-pinned MY-FPL-DATA profile."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from .day1_master_presentation import speech_arguments
from .day1_shared_inputs import INPUTS, materialize_source

PROFILE = "configs/voice_narration.yaml"
ENV = "VORTEX_DAY1_VOICE_PROFILE"


def read_profile(path):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != INPUTS[PROFILE]:
        raise ValueError("Day 1 MY-FPL-DATA voice profile failed its approved digest")
    source = json.loads(raw)
    for variant in ("default", "animated"):
        speech_arguments(source, variant)
    return source


def settings(source=None, *, visual_type=None):
    if source is None:
        path = os.environ.get(ENV)
        if not path:
            raise RuntimeError("Day 1 requires its approved MY-FPL-DATA voice profile; no local preset is allowed")
        source = read_profile(path)
    # WC-FH designates specific visual types, not every section with animation.
    variant = "animated" if visual_type in source.get("animated_visual_types", ()) else "default"
    return speech_arguments(source, variant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile-root", required=True, type=Path)
    args = parser.parse_args()
    materialize_source(args.profile_root, os.environ.get("FPL_DATA_READ_TOKEN"), voice_only=True)
    settings(read_profile(args.profile_root / PROFILE))
    print("Day 1: pinned MY-FPL-DATA voice profile validated.")


if __name__ == "__main__":
    main()
