"""Day 1 render profile, shared by rendering, QA and private upload."""
from dataclasses import dataclass
import math
import os
import subprocess
import json
ENV = "VORTEX_DAY1_RENDER_PROFILE"

@dataclass(frozen=True)
class RenderProfile:
    name: str
    width: int
    height: int
    fps: int
    remotion_scale: float
    crf: int

    @property
    def size(self):
        return (self.width,self.height)

    def verify(self,width,height,fps):
        if (width,height)!=self.size or not math.isfinite(float(fps)) or float(fps)!=self.fps:
            raise RuntimeError(f"{self.name} requires {self.width}x{self.height} at {self.fps}fps; found {width}x{height} at {fps}fps")

PROFILES = {
    "draft": RenderProfile("draft",854,480,10,.5,24),
    "final": RenderProfile("final",3840,2160,30,2,18),
}

def profile(name=None):
    name = os.environ.get(ENV,"final") if name is None else name
    if not isinstance(name,str) or name.lower() not in PROFILES:
        raise ValueError(f"Invalid Day 1 render profile: {name!r}")
    return PROFILES[name.lower()]

def probe(path,selected=None):
    selected = profile() if selected is None else selected
    raw = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=width,height,avg_frame_rate,r_frame_rate,codec_name,pix_fmt",
        "-of","json",str(path)],text=True)
    row, = json.loads(raw)["streams"]
    a,b = row["avg_frame_rate"].split("/")
    selected.verify(row["width"],row["height"],float(a)/float(b))
    a,b = row["r_frame_rate"].split("/")
    selected.verify(row["width"],row["height"],float(a)/float(b))
    if row["codec_name"]!="h264" or row["pix_fmt"]!="yuv420p":
        raise RuntimeError("Day 1 requires H.264/yuv420p")
    return row

def revision_key(revision, *, draft=False, provisional=False):
    key = revision
    if provisional:
        key = f"{key or 'default'}-provisional"
    if draft:
        key = f"{key or 'default'}-draft480p10"
    return key
