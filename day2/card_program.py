"""New editorial content; leave the existing media assembler/uploader unchanged."""
import asyncio, json, os, subprocess
from pathlib import Path
from . import data, master
from .card_episode import planning
from .expert_panel import collect
from .card_assets import stage
from .card_audio import synthesize, sha
from .broadcast_card import BroadcastCard
from .private_preview import render, load_verified
from .delivery_qa import verify_delivery

def execute(notebook,quality):
    from .shared import SPECS
    if quality.lower() not in SPECS:
        raise ValueError("Unsupported Day 2 quality")
    root=Path(os.environ["DAY2_OUTPUT_ROOT"]).resolve()
    shared=Path(os.environ["DAY2_SHARED_ROOT"]).resolve()
    if root==shared or not root.is_relative_to(shared.parent) or not notebook.is_file():
        raise ValueError("Invalid existing isolated Day 2 output/input contract")
    root.mkdir(mode=0o700,exist_ok=False)
    for name in ("Data","MP4","MP3"):(root/name).mkdir()
    edition=json.loads((shared/"edition.json").read_text())
    hub_revision=subprocess.check_output(["git","-C",".day2-master-data","rev-parse","HEAD"],text=True).strip()
    hub_dir=root/"Data"/"hub"
    data.run(hub_dir,hub_revision)
    manifest, observations = load_verified(hub_dir)
    gw=manifest["next_gameweek"]
    if edition["gameweek"]!=gw or edition["season"].replace("–","-")!=manifest["season"].replace("–","-"):
        raise ValueError("Hub and production edition disagree")
    forecast=master.load_edition(observations["bootstrap"],observations["fixtures"],gw)
    if forecast is None: raise ValueError("Canonical player forecast is missing")
    panel=collect()
    official_news=json.loads((shared/"bootstrap.json").read_text())
    manifest,obs,evidence,cards,scripts=planning(hub_dir,forecast,panel,official_bootstrap=official_news)
    assets=root/"Data/card-assets";stage(cards,obs["bootstrap"],assets,hub_revision)
    from .run_notebook import _configure_edge_transport, _verify_edge_ryan
    from .voice import VOICE, PROFILE
    _configure_edge_transport()
    async def voices():
        await _verify_edge_ryan({"voice":VOICE,**PROFILE})
        import edge_tts
        from aiohttp import ClientConnectionError
        results=[]
        for i,script in enumerate(scripts):
            target=root/"MP3"/f"card-{i:02d}.mp3"
            card=cards[i]; choices=card.get("narration_variants") or [script]
            limit=card.get("narration_limit")
            for version in choices:
                for attempt in range(2):
                    try:
                        receipt=await synthesize(version,target,category=card["category"])
                        break
                    except (TimeoutError,edge_tts.exceptions.NoAudioReceived,ClientConnectionError):
                        target.unlink(missing_ok=True)
                        if attempt:raise
                        await asyncio.sleep(2)
                if not limit or receipt["duration"]<=limit:
                    scripts[i]=version
                    results.append(receipt)
                    break
                target.unlink(missing_ok=True)
            else:
                raise RuntimeError(f"Ryan could not fit card {i+1} within {limit} seconds without changing the voice")
        return results
    receipts=asyncio.run(voices())
    paths=[root/"MP3"/f"card-{i:02d}.mp3" for i in range(len(cards))]
    output=root/"MP4/FPL_VORTEX_DAY2_FINAL.mp4"
    render(BroadcastCard(assets),cards,paths,output,receipts=receipts,outro_seconds=6)
    verify_delivery(output,(3840,2160,30))
    if quality=="DRAFT":
        # Existing optional draft mode remains functional; final is native UHD.
        draft=output.with_suffix(".draft.mp4")
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(output),"-vf","scale=854:480,fps=10",
                        "-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p",
                        "-c:a","copy","-video_track_timescale","90000",str(draft)],check=True)
        draft.replace(output)
    delivery=verify_delivery(output,SPECS[quality.lower()])
    write_record(root,edition,manifest,forecast,evidence,cards,scripts,receipts,delivery)

def write_record(root,edition,manifest,forecast,evidence,cards,scripts,receipts,delivery):
    root=Path(root)
    gw=manifest["next_gameweek"]
    hub_revision=manifest["hub_revision"]
    output=root/"MP4/FPL_VORTEX_DAY2_FINAL.mp4"
    actions={s:[{"id":c["player"]["id"],"name":c["display_name"],"verdict":c.get("decision_verdict",c["category"])} for c in cards if c["category"]==s] for s in ("BUY","SELL","HOLD")}
    record={"schema":"day2-buy-sell-hold-v1","gameweek":gw,"season":edition["season"],
            "program_sha256":sha(output),"forecast_sha256":forecast["forecast_sha256"],"hub_sha256":manifest["sha256"],"hub_revision":hub_revision,
            "forecast_model":forecast["selected_player_model"],"source_experts":evidence["reported_experts"],
            "source_mode":"public aggregate","delivery":delivery,
            "cards":[{"id":c["player"]["id"],"category":c["category"],"verdict":c.get("decision_verdict",c["category"]),"narration_limit":c.get("narration_limit"),"name":c["display_name"],"narration":s,"audio":r} for c,s,r in zip(cards,scripts,receipts)],
            "scene_06_traps_blueprint":{"title":"BUY / SELL / HOLD","target_gw":gw,"transfer_board":{"gw":gw,"actions":actions}}}
    (root/"Data/scene_data.json").write_text(json.dumps(record,indent=2))
    (root/"Data/day2_editorial_sources.json").write_text(json.dumps(evidence,indent=2))
    (root/"Data/day2_edition.json").write_text(json.dumps({**edition,"observations":"MY-FPL-DATA","forecast":forecast["selected_player_model"],"fixtures":"MY-FPL-DATA"},indent=2))
