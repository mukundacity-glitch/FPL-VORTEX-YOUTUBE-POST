"""Original model interface: select canonical blocks, not alternative mathematics."""
import re
from dataclasses import dataclass
from hashlib import sha256

# This is the same boundary used by the MY-FPL-DATA original-model runner.
MODEL_LABELS = ("0", "1", "2", "3", "5", "6", "7", "7A", "8", "9", "12",
                "13", "13A", "13B", "13C", "13D", "13E", "13F")


@dataclass(frozen=True)
class ModelSource:
    source_sha256: str
    blocks: tuple


def model_source(source):
    marker = re.compile(r"(?m)(?=^# ={20,}\n# [^\n]*\bCELL\s+\d+[A-Za-z]?\b[^\n]*\n)")
    cells = [part for part in marker.split(source) if part.strip()]
    if len(cells) != 33:
        raise ValueError("Unexpected canonical 33-cell source")
    blocks = []
    for cell in cells[1:19]:
        match = re.search(r"(?m)^# [^\n]*\bCELL\s+(\d+[A-Za-z]?)\b", cell)
        if not match:
            raise ValueError("Missing model cell label")
        blocks.append((match.group(1), cell))
    if tuple(label for label, _ in blocks) != MODEL_LABELS:
        raise ValueError("Unexpected canonical model block order")
    return ModelSource(sha256(source.encode("utf-8")).hexdigest(), tuple(blocks))
