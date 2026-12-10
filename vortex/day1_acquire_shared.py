"""Stage one trusted MY-FPL-DATA artifact; keep credentials out of the render."""
import os
from pathlib import Path

from vortex.master_forecast_transport import acquire_edition


def main():
    token = os.environ.pop("VORTEX_MASTER_ACTIONS_TOKEN", "")
    if not token:
        raise SystemExit("Day 1 needs read-only access to MY-FPL-DATA Actions artifacts")
    raw, evidence = acquire_edition(int(os.environ["VORTEX_MASTER_RUN_ID"]),
                                   os.environ["VORTEX_MASTER_ENGINE_SHA"],token,
                                   **({"draft_preview": True} if os.environ.get("DAY1_RENDER_ONLY") == "true" else {}))
    destination = Path(os.environ["RUNNER_TEMP"]) / "vortex-day1-shared.zip"
    with os.fdopen(os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(raw)
    print("Acquired one verified canonical forecast artifact:",evidence["artifact_id"])


if __name__ == "__main__":
    main()
