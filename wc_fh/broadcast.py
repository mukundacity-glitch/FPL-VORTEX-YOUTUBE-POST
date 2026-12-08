"""4K WC/FH broadcast cards and measured Ryan narration; no notebook or Drive."""
from __future__ import annotations
import hashlib, json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
from .controls import chip_slug
from .render_qa import verify_exported_visuals
from .model import BUDGET, MODEL
from .standalone_support import (
    AUDIO_URLS,
    TEMPLATE_URLS,
    _download,
    _download_template,
    _font,
    _probe_duration,
    _probe_video,
    _run_ffmpeg,
    _spoken_line,
    _synthesise_narration,
    _write_captions,
)

from design_system.landscape import enabled as landscape_enabled, profile as landscape_profile
W,H,FPS = 3840,2160,landscape_profile()["fps"] if landscape_enabled() else 24
PANEL=(210,510,3630,1790)
ACCENTS={"Wildcard":(155,215,193),"Free Hit":(222,192,130)}

def file_digest(path):
    digest=hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda:handle.read(1024*1024),b""):
            digest.update(block)
    return digest.hexdigest()

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def scene_copy(plan):
    p = plan["players"]
    gw = plan["weeks"][0]
    chip = plan["chip"]
    lineup = plan["lineups"][0]
    byid = {x["id"]:x for x in p}
    cap = byid[lineup["captain_id"]]
    vice = byid[lineup["vice_captain_id"]]
    bench = [x for x in p if x["id"] not in {y["id"] for y in lineup["starting_xi"]}]
    horizon = f"GW{gw}–{plan['weeks'][-1]}" if chip == "Wildcard" else f"GW{gw} only"
    return [
        dict(title=f"GAMEWEEK {gw} | {chip.upper()}", subtitle=f"{horizon} · {plan['selection'].upper()} SELECTION",
             kind="overview", lines=[f"£{plan['cost']/10:.1f}m squad • £{(BUDGET-plan['cost'])/10:.1f}m remaining",
                 f"Opening XI: {lineup['formation']} • {lineup['captain_adjusted_xpts']:.1f} est. points incl. captain",
                 f"Captain: {cap['name']}   |   Vice: {vice['name']}",
                 "Official FPL next-round estimate; future rounds use fixture-adjusted form and points per game.",
                 "£100m purchase-price benchmark, not your personal selling-value budget."],
             narration=[f"Gameweek {gw}. Is the {chip} chip worth playing? Here is a complete fifteen-player comparison from FPL VORTEX.",
                        f"This {'rebuild covering '+str(len(plan['weeks']))+' rounds' if chip=='Wildcard' else 'one-round Free Hit'} costs {plan['cost']/10:.1f} million pounds under a one hundred million pound benchmark. "
                        "Your personal selling value may differ.",
                        f"The opening formation is {lineup['formation'].replace('-', ', ')}. {cap['name']} is the captain and {vice['name']} is the vice captain. "
                        "The next-round numbers come from official FPL estimates; later rounds are a transparent fixture-adjusted estimate, not a guaranteed return."]),
        dict(title="THE COMPLETE 15-PLAYER SQUAD", subtitle="LIVE PURCHASE PRICES • CURRENT OFFICIAL CLUBS",kind="squad",
             narration=[f"Here is the full {chip} squad, with two goalkeepers, five defenders, five midfielders and three forwards.",
                        *["The " + {"GK":"goalkeepers","DEF":"defenders","MID":"midfielders","FWD":"forwards"}[position]
                          + " are " + ", ".join(f"{x['name']} of {x['club_name']}" for x in p if x["position"]==position) + "."
                          for position in ("GK","DEF","MID","FWD")],
                        "Keep the budget and the three-per-club limit in mind. Every purchase price is taken from the live official snapshot."]),
        dict(title="STARTING XI & CAPTAINCY", subtitle=f"GW{gw} • {lineup['formation']} • BENCH SHOWN BELOW",kind="pitch",
             narration=[f"For Gameweek {gw}, this is the suggested starting eleven. The captaincy goes to {cap['name']} based on the available next-round estimate.",
                        *[{"GK":"In goal, ","DEF":"At the back, ","MID":"In midfield, ","FWD":"Up front, "}
                          [position]+", ".join(x["name"] for x in lineup["starting_xi"] if x["position"]==position)+"."
                          for position in ("GK","DEF","MID","FWD")],
                        "On the bench: "+", ".join(x["name"] for x in bench)+". Check late fitness news before committing."]),
        dict(title="WILDCARD ROADMAP" if chip=="Wildcard" else "FREE HIT FINAL CHECK",
             subtitle="WEEKLY ESTIMATES • CAPTAIN INCLUDED" if chip=="Wildcard" else "ONE-WEEK FIXTURE AND AVAILABILITY CHECK",
             kind="roadmap", lines=[f"GW{x['gameweek']}  |  {x['formation']}  |  C: {byid[x['captain_id']]['name']}  |  {x['captain_adjusted_xpts']:.1f} est. pts"
                                      for x in plan["lineups"]]
                  + ["Check injury updates and your actual budget before the deadline.",
                     "Follow FPL VORTEX for the next evidence-led briefing."],
             narration=[("For a Wildcard, consider the squad beyond this week. The following are fixture-adjusted estimates, not the original notebook model."
                         if chip=="Wildcard" else "The Free Hit is a one-week decision. Do not treat this team as a long-term rebuild."),
                        *[f"Gameweek {x['gameweek']}: {byid[x['captain_id']]['name']} is the suggested captain, with {x['captain_adjusted_xpts']:.1f} estimated points including the captain."
                          for x in plan["lineups"]],
                        "Check the latest team news and official deadline. Thanks for watching FPL VORTEX."]),
    ]

def graphic(master, destination, plan, scene, index):
    with Image.open(master) as src:
        image=src.convert("RGB").resize((W,H),Image.Resampling.LANCZOS)
    original=image.copy()
    d=ImageDraw.Draw(image)
    from design_system.theme import enabled, palette
    theme = palette() if enabled() else {}
    accent=theme.get("primary_accent", ACCENTS[plan["chip"]])
    def text(x,y,value,size=50,maxw=1000,anchor="lt",color=(245,248,252),bold=True):
        value=str(value)
        while size>28 and d.textlength(value,font=_font(size,bold))>maxw:
            size-=2
        f=_font(size,bold)
        if d.textlength(value,font=f)>maxw:
            raise ValueError("Graphic text does not fit: "+value)
        d.text((x,y),value,font=f,fill=color,anchor=anchor)
    d.rounded_rectangle(PANEL,radius=45,fill=theme.get('canvas_primary',(10,18,28)),outline=accent,width=5)
    text(290,550,scene["subtitle"],50,2900,color=accent)
    text(3550,550,f"{index+1:02d} / 04",45,250,anchor="rt",color=accent)
    text(290,625,scene["title"],100,3180)
    d.line((290,755,3550,755),fill=accent,width=3)
    def card(x,y,width,height,player,captain=False,vice=False):
        d.rounded_rectangle((x,y,x+width,y+height),radius=24,fill=theme.get('elevated_surface',(23,36,49)),outline=accent,width=3)
        text(x+width/2,y+18,player["name"]+(" (C)" if captain else " (VC)" if vice else ""),56,width-35,anchor="mt")
        text(x+width/2,y+90,f"{player['club']} • £{player['price_tenths']/10:.1f}m",42,width-35,anchor="mt",color=accent)
    if scene["kind"]=="squad":
        for row,position in enumerate(("GK","DEF","MID","FWD")):
            players=[p for p in plan["players"] if p["position"]==position]
            text(305,805+row*220,position,54,240,color=accent)
            for col,p in enumerate(players):
                card(615+col*575,790+row*220,550,165,p)
    elif scene["kind"]=="pitch":
        xi=plan["lineups"][0]
        d.rounded_rectangle((300,785,2470,1645),radius=30,fill=(17,62,55),outline=(126,178,150),width=4)
        d.line((300,1215,2470,1215),fill=(126,178,150),width=3)
        for row,pos in enumerate(("GK","DEF","MID","FWD")):
            players=[p for p in xi["starting_xi"] if p["position"]==pos]
            for col,p in enumerate(players):
                x=int(1385+(col-(len(players)-1)/2)*410-195)
                card(x,804+row*205,390,145,p,p["id"]==xi["captain_id"],p["id"]==xi["vice_captain_id"])
        text(2530,805,"BENCH",56,950,color=accent)
        bench=[p for p in plan["players"] if p["id"] not in {q["id"] for q in xi["starting_xi"]}]
        for row,p in enumerate(bench):
            card(2520,885+row*185,1010,145,p)
    else:
        lines=scene["lines"]
        step=min(155,850//len(lines))
        for row,line in enumerate(lines):
            y=800+row*step
            d.rounded_rectangle((290,y,3550,y+step-10),radius=16,fill=theme.get('card_surface',(22,34,47)))
            text(330,y+18,line,58,3100,bold=row==0)
    d.rounded_rectangle((290,1735,3550,1750),radius=6,fill=(55,65,77))
    # Check the entire immutable exterior, not just four pixels.
    for box in ((0,0,W,PANEL[1]),(0,PANEL[3]+1,W,H),(0,PANEL[1],PANEL[0],PANEL[3]+1),(PANEL[2]+1,PANEL[1],W,PANEL[3]+1)):
        if ImageChops.difference(image.crop(box),original.crop(box)).getbbox():
            raise RuntimeError("Original artwork outside the content area changed")
    destination.parent.mkdir(parents=True,exist_ok=True)
    image.save(destination,"PNG")
    return destination

def prepare_media(assets):
    assets.mkdir(parents=True,exist_ok=True)
    templates={key:_download_template(key,url,assets) for key,url in TEMPLATE_URLS.items()}
    for name,url in AUDIO_URLS.items():
        _download(url,assets/name,minimum_bytes=10000)
    # Use returned verified paths rather than infer filenames.
    return templates

def encode_still(image, audio, output, duration, *, music=None, accent=None):
    args=["-loop","1","-framerate",str(FPS),"-i",str(image),"-i",str(audio)]
    vf=f"scale={W}:{H},fps={FPS},setsar=1"
    if accent:
        color="0x%02x%02x%02x"%accent
        for i in range(12):
            x=290+3260*i//12
            width=290+3260*(i+1)//12-x
            vf+=f",drawbox=x={x}:y=1735:w={width}:h=15:color={color}:t=fill:enable='gte(t,{duration*i/12:.5f})'"
    vf+=",format=yuv420p"
    if music:
        args+=["-stream_loop","-1","-i",str(music),"-filter_complex",
               f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={duration:.4f}[speech];"
               f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.08,atrim=duration={duration:.4f}[bed];"
               "[speech][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.96[a]",
               "-map","0:v:0","-map","[a]"]
    else:
        args+=["-map","0:v:0","-map","1:a:0","-af",f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={duration:.4f}"]
    _run_ffmpeg([*args,"-t",f"{duration:.4f}","-vf",vf,"-r",str(FPS),"-c:v","libx264","-preset","veryfast",
                 "-crf","20","-threads","4","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-ac","2",
                 "-movflags","+faststart",str(output)],timeout=1200)

def concat(paths, output, directory, name):
    index=directory/name
    index.write_text("".join("file '"+str(p.resolve()).replace("'","'\\''")+"'\n" for p in paths))
    _run_ffmpeg(["-f","concat","-safe","0","-i",str(index),"-c","copy","-movflags","+faststart",str(output)],timeout=1200)

def render_plan(root,assets,masters,plan):
    key=chip_slug(plan["chip"])+"_"+plan["selection"].lower()
    work=root/"audio"/key
    work.mkdir(parents=True,exist_ok=True)
    analysis=root/"analysis"
    analysis.mkdir(parents=True,exist_ok=True)
    output=root/"mp4"/key/"final"/f"{key}_Combined.mp4"
    output.parent.mkdir(parents=True,exist_ok=True)
    master=masters["A" if plan["chip"]=="Wildcard" else "B"]
    scenes=scene_copy(plan)
    opening,closing=work/"opening.mp4",work/"outro.mp4"
    encode_still(master,assets/"opening.mp3",opening,8)
    encode_still(master,assets/"outro.mp3",closing,8)
    clips=[opening]
    pngs, timeline=[],[]
    caption_texts, speech_lengths, padded_lengths, timings = [],[],[],[]
    offset=0.0
    for idx,scene in enumerate(scenes):
        png=graphic(master,root/"slides"/key/f"{idx+1:02d}.png",plan,scene,idx)
        pngs.append(str(png))
        segments=[]
        cues=[]
        elapsed=0.0
        for j,line in enumerate(scene["narration"]):
            raw=work/f"{idx}-{j}.mp3"
            spoken_text = _spoken_line(line)
            _synthesise_narration(spoken_text,raw)
            spoken=_probe_duration(raw)
            if not math.isfinite(spoken) or spoken <= 0:
                raise RuntimeError("Invalid measured narration duration.")
            duration=math.ceil((spoken+0.25)*FPS)/FPS
            caption_texts.append(spoken_text)
            speech_lengths.append(spoken)
            padded_lengths.append(duration)
            timing = raw.with_suffix(".timing.json")
            timings.append(json.loads(timing.read_text()) if timing.is_file() else [])
            padded=work/f"{idx}-{j}.m4a"
            _run_ffmpeg(["-i",str(raw),"-af",f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={duration:.4f}","-c:a","aac","-b:a","192k",str(padded)])
            segments.append(padded)
            cues.append(dict(segment_id=f"{idx}-{j}",text=line,start=round(elapsed,5),
                             end=round(elapsed+spoken,5),alignment="measured_segments"))
            elapsed+=duration
        voice=work/f"scene-{idx}.m4a"
        concat(segments,voice,work,f"voice-{idx}.txt")
        duration=math.ceil(max(elapsed,_probe_duration(voice))*FPS)/FPS
        clip=work/f"scene-{idx}.mp4"
        encode_still(png,voice,clip,duration,music=assets/"Background_music.mp3",accent=ACCENTS[plan["chip"]])
        clips.append(clip)
        timeline.append(dict(scene_id=f"scene-{idx+1}",title=scene["title"],start_seconds=round(offset,3),
                             duration_seconds=duration,narration_timeline=cues,
                             timing=dict(status="measured",player_alignment="measured_segments")))
        actual_duration = _probe_duration(clip)
        # Align the next scene to the exported clip, including codec padding.
        padded_lengths[-1] += actual_duration - elapsed
        offset += actual_duration
    clips.append(closing)
    joined=work/"joined.mp4"
    concat(clips,joined,work,"video.txt")
    # A final constant-frame-rate pass removes concat timestamp discontinuities.
    _run_ffmpeg(["-i",str(joined),"-vf",f"fps={FPS},setsar=1,format=yuv420p","-r",str(FPS),
                 "-fps_mode","cfr","-c:v","libx264","-preset","veryfast","-crf","20",
                 "-threads","4","-c:a","aac","-b:a","192k","-movflags","+faststart",str(output)],timeout=1800)
    caption_modes = _write_captions(caption_texts,speech_lengths,padded_lengths,
        start_offset=_probe_duration(opening),destination=analysis/f"{key}_captions.srt",word_timings=timings)
    (analysis/f"{key}_narration.txt").write_text("\n\n".join(caption_texts)+"\n",encoding="utf-8")
    probe = _probe_video(output)
    if (probe["width"], probe["height"]) != (W, H) or probe["frame_rate"] not in ({f"{FPS}/1"} if landscape_enabled() else {"24/1", "24000/1001"}):
        raise RuntimeError(f"WC/FH output must be 4K at {FPS}fps")
    # Decode all frames to catch truncated/corrupt output.
    _run_ffmpeg(["-v","error","-xerror","-i",str(output),"-f","null","-"],timeout=1200)
    write_json(analysis/f"{key}_scene_manifest.json",timeline)
    write_json(analysis/f"{key}_media_audit.json",dict(media_effects_version="standalone-progress-v1",
              background_music_volume=0.08,opening_duration=_probe_duration(opening),body_duration=offset,
              footer_popup={"audio":"muted","style":"fixed brand; progress rail only"},
              voice="en-GB-RyanNeural",paid_voice_generation=False,decoded_video=True,model=MODEL,
              captions_burned_in=False,caption_timing=caption_modes,
              video_sha256=file_digest(output)))
    delivery=dict(mode="Final",gameweek=plan["weeks"][0],final_mp4=str(output),slide_pngs_4k=pngs)
    verify_exported_visuals(root,{key:delivery})
    return key,delivery
