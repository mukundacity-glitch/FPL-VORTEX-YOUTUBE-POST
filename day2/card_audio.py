"""Existing Ryan voice, timed to the actual spoken words."""
from pathlib import Path
import hashlib, re, subprocess
from .voice import VOICE, PROFILE

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

async def synthesize(script, path, *, category=None):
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
    return {"voice":VOICE,"settings":PROFILE,"script_sha256":hashlib.sha256(script.encode()).hexdigest(),"audio_sha256":sha(path),"duration":duration,"words":words,"cues":cues(words,duration,category=category)}

def cues(words,duration,*,category=None):
    # Match actual provider word-boundaries, never estimated speech speed.
    tokens=[re.sub(r"[^a-z]","",w["text"].lower()) for w in words]
    groups=(("chart",("he","earned")),("season",("he","played")),("fixtures",("next","up")),("fixtures",("i","project")),("portrait",("id","buy")),("portrait",("id","keep")),("portrait",("id","sell")))
    # All recent-stat narration now shares the zero-stat rule. A complete
    # sample animates its chart; missing metrics direct attention to season totals.
    common=(("chart",("over","his","last")),("season",("across","the","full","season")),
            ("season",("his","settled","season")),("portrait",("hes","available")),
            ("portrait",("hes","a","doubt")))
    groups=groups+common
    if tuple(tokens[:3])==("over","the","next") or tuple(tokens[:2])==("the","next") or tuple(tokens[:4])==("this","is","the","pick"):
        groups=(("fixtures",("over","the","next")),("fixtures",("the","next")),("fixtures",("look","at","the","next")),
                ("portrait",("if","youre","after")),("portrait",("if","youre","looking")),
                ("portrait",("my","next")),("portrait",("the","player","is")),("season",("hes","on")),("season",("hes","already","on")),
                ("chart",("over","his","last")),("season",("across","the","full","season")),
                ("season",("hes","played")),("fixtures",("im","projecting")),
                ("fixtures",("my","model","projects")),("portrait",("the","plan","is","simple")),
                ("portrait",("if","he","improves")),("portrait",("if","he","upgrades")),
                ("portrait",("id","consider")),("portrait",("so","heres","my","call")))
    if tuple(tokens[:3])==("over","the","next") or tuple(tokens[:4])==("this","is","the","pick"):
        groups=tuple(g for g in groups if g[1]!=("the","next"))
    if tokens[:1]==["buy"] and len(tokens)>1 and tokens[1] in ("six","seven","eight","nine","ten"):
        groups=(("fixtures",("buy",tokens[1])),
                ("portrait",("looking","for")),("portrait",("my","pick","at")),
                ("portrait",("im","backing")),("portrait",("is","a","smart","buy")),
                ("portrait",("the","standout")),("season",("hes","banked")),
                ("season",("hes","racked","up")),("season",("hes","collected")),
                ("season",("hes","sitting","at")),("season",("hes","got")),
                ("chart",("over","his","last")),("chart",("in","his","last")),
                ("chart",("across","his","last")),("chart",("looking","back","at","his","last")),
                ("chart",("from","his","last")),("season",("across","the","full","season")),
                ("fixtures",("i","project")),("fixtures",("my","model","gives","him")),
                ("fixtures",("that","points","to")),("fixtures",("im","projecting")),
                ("fixtures",("my","numbers","say")),("portrait",("buy","if","he")),
                ("portrait",("pull","the","trigger")),("portrait",("go","for","it")),
                ("portrait",("bring","him","in")),("portrait",("make","the","switch")),
                ("portrait",("id","back","the","move")),("portrait",("wait","for","team","news")))
    if category in ("SELL","HOLD"):
        # The new short clips emphasize the decision's actual evidence and next
        # fixtures / projection, not a fixed-length or generic slideshow.
        groups=(("season",("hes","lost","his","starting")),
                ("chart",("hes","not","starting")),("chart",("hes","started")),
                ("chart",("hes","made")),("chart",("he","started")),
                ("chart",("his","form")),("chart",("recent","output")),
                ("chart",("points","trend")),("chart",("hes","scored","or")),
                ("fixtures",("his","next","five")),("fixtures",("my","model","says")),
                ("fixtures",("i","project")),("fixtures",("im","projecting")),
                ("fixtures",("the","model","gives")),("fixtures",("the","projection","is")),
                ("fixtures",("next","up")),("fixtures",("his","schedule")),
                ("fixtures",("matches","ahead")),("fixtures",("next","he","faces")),
                ("fixtures",("the","run","starts")),("fixtures",("the","next","two")),
                ("portrait",("no","minus","four")),("portrait",("save","the","transfer")),
                ("portrait",("no","hit")),("portrait",("wait","for","team","news")))
    hits=[]
    for panel, phrase in groups:
        for i in range(len(tokens)-len(phrase)+1):
            if tuple(tokens[i:i+len(phrase)])==phrase:
                hits.append((words[i]["start"],panel));break
    hits=sorted(set(hits))
    return [{"panel":name,"start":start,"end":min(duration,hits[i+1][0] if i+1<len(hits) else duration)} for i,(start,name) in enumerate(hits)]
