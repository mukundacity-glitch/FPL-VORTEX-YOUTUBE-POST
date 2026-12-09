"""Render current official boundary data in five chapters. No upload; narration shares the approved Day 1 policy."""
import argparse
import asyncio
import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image,ImageDraw,ImageFont,ImageChops,ImageStat
from vortex.day1_final_scenes import capture_scene_evidence,scene_timeline
from vortex.day1_prepare_assets import TEMPLATE_URLS,AUDIO_URLS,AUDIO_SHA256,_download
from .boundary_plan import KEYS as SCENE_KEYS, TITLES, plan
from .snapshot import refresh
from .transport import fetch_json

ART={"A":"8db2748ee2665af5035ebfb6f63aa7c55c7a230f","B":"7e0c74351835a7b36c84e062937ea2076068ed34"}
FONT=Path(__file__).resolve().parents[1]/"scene3_assets"/"Inter.ttf"
FPS=30
PALETTE={"panel":"#07192b","outline":"#4e7180","accent":"#7adacb","gold":"#f6c457",
         "title":"#ffffff","detail":"#ddedf3","source":"#a7bec8"}


def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def command(*args):
    p=subprocess.run([str(x) for x in args],capture_output=True,timeout=1200)
    if p.returncode:
        raise RuntimeError(f"{args[0]} failed: {p.stderr.decode(errors='replace')[-900:]}")
    return p.stdout


def probe(path):
    return json.loads(command("ffprobe","-v","error","-show_format","-show_streams","-of","json",path))


def voice_duration(path):
    import array
    info=probe(path)
    if [s["codec_type"] for s in info["streams"]]!=["audio"]:
        raise ValueError("Expected a single narration track")
    seconds=float(info["format"]["duration"])
    if not math.isfinite(seconds) or not 1<=seconds<=180:
        raise ValueError("Invalid measured narration length")
    samples=array.array("h",command("ffmpeg","-v","error","-i",path,"-ac","1","-ar","8000","-f","s16le","-"))
    if not samples or sum(abs(v)>160 for v in samples)<len(samples)*.01:
        raise ValueError("Silent narration")
    return seconds


def fetch_media(work):
    arts={}
    for label,url in TEMPLATE_URLS.items():
        art=work/f"approved-{label}.png"
        _download(url,art,minimum_bytes=10_000)
        data=art.read_bytes()
        if hashlib.sha1(f"blob {len(data)}".encode()+bytes([0])+data).hexdigest()!=ART[label]:
            raise ValueError("Original artwork checksum mismatch")
        arts[label]=art
    music=work/"Background_music.mp3"
    _download(AUDIO_URLS[music.name],music)
    if file_sha(music)!=AUDIO_SHA256[music.name]:
        raise ValueError("Approved music checksum mismatch")
    return arts,music


def still(dest,art,scene,index,ep):
    with Image.open(art) as source:
        image=source.convert("RGB").resize((3840,2160),Image.Resampling.LANCZOS)
    from ..day1_design import boundary_theme
    shared = boundary_theme()
    font_path, palette = FONT, PALETTE
    if shared:
        design, font_path = shared
        c = design["colors"]
        palette = dict(panel=c["navy"], outline=c["cyan"], accent=c["cyan"],
                       gold=c["gold"], title=c["white"], detail=c["grey_text"], source=c["grey_text"])
    d=ImageDraw.Draw(image)
    d.rounded_rectangle((240,480,3600,1700),radius=56,fill=palette["panel"],outline=palette["outline"],width=5)
    def line(y,s,size,role):
        font=ImageFont.truetype(str(font_path),size)
        while d.textlength(s,font=font)>3150 and size>38:
            size-=2
            font=ImageFont.truetype(str(font_path),size)
        if d.textlength(s,font=font)>3150:
            raise ValueError("Official text does not fit safe area")
        d.text((340,y),s,font=font,fill=palette[role])
    line(565,f"{index:02d} / 05    ·    {ep['label'].upper()}    ·    GW{ep['focus_gw']}",60,"accent")
    line(740,scene["title"],112,"gold")
    line(990,scene["headline"],112,"title")
    line(1240,scene["detail"],75,"detail")
    line(1535,"Source: official Fantasy Premier League fixtures and event calendar",48,"source")
    image.save(dest)


async def make_voices(scenes,work):
    import edge_tts
    from ..day1_voice import settings
    speech = settings()
    result=[]
    for i,scene in enumerate(scenes):
        target=work/f"speech-{i}.mp3"
        await edge_tts.Communicate(scene["narration"], **speech).save(str(target))
        voice_duration(target)
        result.append(target)
    return result


def assemble(ep,arts,music,voices,work):
    sections=[]
    if tuple(s["key"] for s in ep["scenes"])!=SCENE_KEYS or len(voices)!=5:
        raise ValueError("Incomplete five-scene source")
    for i,(scene,voice) in enumerate(zip(ep["scenes"],voices)):
        spoken=voice_duration(voice)
        seconds=math.ceil(max(10,spoken+.5)*FPS)/FPS
        pic=work/f"slide-{i}.png"
        still(pic,arts["ABABA"[i]],scene,i+1,ep)
        part=work/f"part-{i}.mp4"
        command("ffmpeg","-v","error","-nostdin","-y","-framerate","30","-i",pic,
                "-i",voice,"-map","0:v:0","-map","1:a:0","-t",f"{seconds:.9f}","-vf","loop=loop=-1:size=1:start=0,setsar=1",
                "-af","aresample=48000,apad","-c:v","libx264","-preset","ultrafast","-tune","stillimage",
                "-threads","2","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-ac","2",part)
        sections.append({"key":scene["key"],"duration":float(probe(part)["streams"][0]["duration"]),
                         "speech_seconds":spoken,"script_sha256":hashlib.sha256(scene["narration"].encode()).hexdigest(),
                         "speech_sha256":file_sha(voice)})
    listing=work/"list.txt"
    listing.write_text("".join(f"file 'part-{i}.mp4'\n" for i in range(5)))
    combined=work/"day1-boundary.mp4"
    command("ffmpeg","-v","error","-nostdin","-y","-f","concat","-safe","1","-i",listing,"-stream_loop","-1",
            "-i",music,"-filter_complex","[1:a]volume=0.075[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.97[a]",
            "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-ar","48000","-ac","2","-movflags","+faststart",combined)
    info=probe(combined)
    tracks=info["streams"]
    if [(t["codec_type"],t["codec_name"]) for t in tracks]!=[("video","h264"),("audio","aac")]:
        raise ValueError("Invalid final programme streams")
    if (tracks[0]["width"],tracks[0]["height"],tracks[0]["r_frame_rate"])!=(3840,2160,"30/1"):
        raise ValueError("Expected a 4K/30 programme")
    runtime=float(info["format"]["duration"])
    specs = {key: (i, title, 0, 1080) for i, (key, title) in enumerate(zip(SCENE_KEYS, TITLES), 1)}
    timeline=scene_timeline({"scene_keys":list(SCENE_KEYS),"sections":sections},runtime,scene_specs=specs)
    evidence=capture_scene_evidence(combined,timeline,work)
    def crop(path):
        with Image.open(path) as im:
            return im.convert("RGB").crop((260,530,3580,1650)).resize((830,280))
    for i,item in enumerate(evidence):
        diff=ImageChops.difference(crop(work/item["screenshot"]),crop(work/f"slide-{i}.png"))
        if max(ImageStat.Stat(diff).mean)>3:
            raise ValueError("Chapter sample differs from intended scene")
        item.pop("screenshot")
    return {"schema":1,"mode":ep["mode"],"snapshot_id":ep["snapshot_id"],
            "content_revision":ep["content_revision"],"scene_keys":list(SCENE_KEYS),
            "sections":sections,"verified_final_scenes":evidence,"duration":runtime,
            "video_sha256":file_sha(combined),"music_sha256":file_sha(music)}


def verify_current(original,current):
    # An elapsed deadline or changed fixture assignments/results can invalidate
    # the story during a long render. Ignore unrelated transfer-count updates.
    for key in ("season","mode","review_gw","preview_gw","scenes"):
        if original[key] != current[key]:
            raise ValueError("Official boundary facts changed during render; start a fresh run")


def optional_gw(value):
    return None if value in ("","null","None") else int(value)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--mode",choices=("season_opening","season_closing","blank_preview"),required=True)
    p.add_argument("--expected-review",type=optional_gw,required=True)
    p.add_argument("--expected-preview",type=optional_gw,required=True)
    a=p.parse_args()
    snapshot=refresh(fetch_json).require_fresh()
    ep=plan(snapshot)
    if (ep["mode"],ep["review_gw"],ep["preview_gw"])!=(a.mode,a.expected_review,a.expected_preview):
        raise SystemExit("Official boundary edition changed after preflight; rerun")
    a.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=a.output) as tmp:
        work=Path(tmp)
        arts,music=fetch_media(work)
        voices=asyncio.run(make_voices(ep["scenes"],work))
        audit=assemble(ep,arts,music,voices,work)
        snapshot.require_fresh()
        verify_current(ep,plan(refresh(fetch_json).require_fresh()))
        from ..day1_voice import settings
        audit.update(voice=settings()["voice"],verified=True,publication="not_submitted")
        (work/"audit.json").write_text(json.dumps(audit,indent=2)+"\n")
        for name in ("day1-boundary.mp4","audit.json"):
            (work/name).replace(a.output/name)
    print("Verified Day 1 boundary render: five scenes, Ryan narration, 4K/30. Not published.")


if __name__=="__main__":
    main()
