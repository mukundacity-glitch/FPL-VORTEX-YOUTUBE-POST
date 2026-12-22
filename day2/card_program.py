"""New editorial content; leave the existing media assembler/uploader unchanged."""
import asyncio, json, os, subprocess
from pathlib import Path
from . import data, master
from .card_episode import planning
from .expert_panel import collect
from .card_assets import stage
from .card_audio import synthesize, sha
from .story_takeaways import prepare_takeaways, speak_supplements
from .story_structure import StoryCard, structure, editorial_cues, section_transitions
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
    data.run(hub_dir,hub_revision,updates=json.loads((shared/"live_updates.json").read_text()))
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
    async def editorial_audio():
        player_receipts=await voices()
        takeaway_scenes=prepare_takeaways(cards,gw,manifest["season"])
        opening,close=structure(cards,manifest,takeaway_scenes)
        transitions=section_transitions(cards,manifest)
        supplements=await speak_supplements(opening+transitions+takeaway_scenes+[close],root,synthesize)
        return player_receipts,supplements,len(opening),len(transitions)
    receipts,supplements,opening_count,transition_count=asyncio.run(editorial_audio())
    paths=[root/"MP3"/f"card-{i:02d}.mp3" for i in range(len(cards))]
    output=root/"MP4/FPL_VORTEX_DAY2_FINAL.mp4"
    # Only the editorial scene list changes. Keep the original renderer,
    # native UHD, frame clock, audio encoder, output path and delivery QA.
    intro=supplements[:opening_count]
    transitions=supplements[opening_count:opening_count+transition_count]
    payoff=supplements[opening_count+transition_count:]
    switches={scene["section"]:(scene,path,receipt) for scene,path,receipt,_ in transitions}
    for receipt in receipts:
        receipt["cues"]=editorial_cues(receipt)
    timeline=[(s,p,r) for s,p,r,_ in intro]
    for scene,path,receipt in zip(cards,paths,receipts):
        if scene["category"] in switches:
            timeline.append(switches.pop(scene["category"]))
        timeline.append((scene,path,receipt))
    timeline.extend((s,p,r) for s,p,r,_ in payoff)
    if switches:
        raise ValueError("Missing section for editorial transition")
    scenes,scene_paths,scene_receipts=map(list,zip(*timeline))
    evidence["supplemental_scenes"]=[{**scene,"actual_narration":spoken,"audio":receipt}
                                    for scene,_,receipt,spoken in supplements]
    # Exact measured scene timings; the unchanged renderer rounds each narration
    # plus its existing half-second tail to the existing 30fps sample clock.
    import math
    cursor=0
    chapters=[]
    for scene,receipt in zip(scenes,scene_receipts):
        chapters.append({"start_seconds":cursor/30,"title":scene.get("heading",scene.get("display_name")),
                         "verdict":scene.get("decision_verdict"),"narration_seconds":receipt["duration"]})
        cursor+=math.ceil((receipt["duration"]+.5)*30)
    evidence["editorial_timing"]={"relative_to":"Day 2 content, before original shared opening/outro mix","chapters":chapters}
    evidence["editorial_review"]={"data_time":manifest.get("source_snapshot_at"),
           "target_deadline":manifest.get("target_deadline"),
           "volatile_items":[{"id":c["player"]["id"],"name":c["display_name"],"check":"availability, minutes, market price","before":manifest.get("target_deadline")} for c in cards
                             if c["research_note"]["search_required"] or c["decision_verdict"]=="WATCH"],
           "notes":"Unverified news discovery is not used as fact. Confirm lineup and prices before deadline. Existing publishing fields remain unchanged."}
    render(StoryCard(assets),scenes,scene_paths,output,receipts=scene_receipts,outro_seconds=6)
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
