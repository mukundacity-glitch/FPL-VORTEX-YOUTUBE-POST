"""Existing Ryan voice, timed to the actual spoken words."""
from pathlib import Path
import hashlib, re, subprocess
from .voice import VOICE, PROFILE

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

async def synthesize(script, path):
    import edge_tts
    words=[]
    with Path(path).open("wb") as stream:
        async for chunk in edge_tts.Communicate(script,voice=VOICE,**PROFILE,boundary="WordBoundary",connect_timeout=10,receive_timeout=25).stream():
            if chunk["type"]=="audio":
                stream.write(chunk["data"])
            elif chunk["type"]=="WordBoundary":
                words.append({"text":chunk["text"],"start":chunk["offset"]/10_000_000,"end":(chunk["offset"]+chunk["duration"])/10_000_000})
    if not words or Path(path).stat().st_size<1000 or any(w["end"]<=w["start"] for w in words):
        raise RuntimeError("Ryan returned incomplete speech or timing")
    duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(path)],text=True))
    if not 2<=duration<=90 or words[-1]["end"]>duration+.1:
        raise RuntimeError("Ryan duration not aligned with word boundaries")
    return {"voice":VOICE,"settings":PROFILE,"script_sha256":hashlib.sha256(script.encode()).hexdigest(),"audio_sha256":sha(path),"duration":duration,"words":words,"cues":cues(words,duration)}

def cues(words,duration):
    # Match actual provider word-boundaries, never estimated speech speed.
    tokens=[re.sub(r"[^a-z]","",w["text"].lower()) for w in words]
    groups=(("chart",("he","earned")),("season",("he","played")),("fixtures",("next","up")),("fixtures",("i","project")),("portrait",("id","buy")),("portrait",("id","keep")),("portrait",("id","sell")))
    hits=[]
    for panel, phrase in groups:
        for i in range(len(tokens)-len(phrase)+1):
            if tuple(tokens[i:i+len(phrase)])==phrase:
                hits.append((words[i]["start"],panel));break
    hits.sort()
    return [{"panel":name,"start":start,"end":min(duration,hits[i+1][0] if i+1<len(hits) else duration)} for i,(start,name) in enumerate(hits)]
