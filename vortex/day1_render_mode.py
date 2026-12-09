"""Explicit Day 1 delivery formats. Draft never changes final upload identity."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class RenderMode:
    name: str
    width: int
    height: int
    fps: int
    browser_scale: float
    preset: str
    crf: str

    @property
    def size(self):
        return (self.width, self.height)

    def verify(self, width, height, fps):
        if (width, height) != self.size or abs(fps - self.fps) > .05:
            raise ValueError(f"{self.name}: expected {self.width}x{self.height} at {self.fps} fps; "
                             f"received {width}x{height} at {fps} fps")


FINAL = RenderMode("final", 3840, 2160, 30, 2, "veryfast", "18")
DRAFT = RenderMode("draft", 854, 480, 10, .45, "ultrafast", "26")
MODES = {"draft": DRAFT, "final": FINAL}


def render_mode():
    key = os.environ.get("VORTEX_DAY1_RENDER_MODE", "final").strip().lower()
    if key not in MODES:
        raise ValueError(f"Unsupported Day 1 render mode: {key!r}")
    return MODES[key]


def video_title(title, mode):
    if mode == "draft":
        prefix = "[DRAFT] "
        return (prefix + title)[:100].rstrip()
    return title
