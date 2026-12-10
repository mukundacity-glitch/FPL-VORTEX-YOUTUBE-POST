"""Single research command: paired forecasts, team replay, main-content handoff."""
from argparse import ArgumentParser
import json
from pathlib import Path
from .stage4b import run as normalize_live
from .stage4c import run_live_pipeline
from .live_observations import capture_observations, save_observations
from .benchmark.team_retrospective import replay
from .main_content_handoff import build


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--history-cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    output=a.output.resolve()
    if output==root or root in output.parents:
        raise ValueError("Choose scratch output outside the repository")
    output.mkdir(parents=True,exist_ok=False)
    cap=capture_observations()
    doc=normalize_live(history_cache=a.history_cache,capture=lambda:cap)
    for name in ("original","low_direct_prior"):
        forecast=run_live_pipeline(history_cache=a.history_cache,model=name,prepare=lambda **kw:doc)
        save_observations(output/"forecasts",forecast)
        payload=build(forecast)
        save_observations(output/"main-content-handoff",payload)
        print("Validated main-content research handoff:",name,flush=True)
    result=replay(doc,cap["official"])
    (output/"stage5-team-replay.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(result,indent=2),flush=True)
    print("Research output:",output)
    print("Production disabled; Value Board untouched; full video not rendered.")


if __name__=="__main__":
    main()
