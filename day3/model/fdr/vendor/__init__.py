"""Read-only, byte-verified copies of the original FPL VORTEX model code."""
from hashlib import sha256
from pathlib import Path

SOURCE_PATH = Path(__file__).with_name("day3_fixture_forecast.py")
SOURCE_SHA256 = "570481e1ec07d5c7c346b905fd58dac9d8f634db319c4bd000ef8a1fded11eef"


def verified_source(expected: str) -> bytes:
    """Never execute a downloaded module or silently substitute a different model."""
    if expected != SOURCE_SHA256:
        raise ValueError("Configured VORTEX forecast model differs from bundled revision")
    raw = SOURCE_PATH.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Bundled VORTEX forecast model checksum mismatch")
    return raw
