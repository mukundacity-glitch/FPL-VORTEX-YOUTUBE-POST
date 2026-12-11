import asyncio
import io
import json
import subprocess

import pytest
from PIL import Image

from day3.frame_pipe import frame_spans, jpeg_encoder


@pytest.mark.parametrize(
    ("samples", "fps", "frames", "expected"),
    [([0, .1, .5, 1], 60, 60, [6, 24, 30, 0]),
     ([0, .001, .05, .1], 60, 6, [0, 3, 3, 0]),
     ([0], 60, 1, [1])],
)
def test_frame_spans_hold_samples_on_the_exact_output_grid(samples, fps, frames, expected):
    assert frame_spans(samples, fps, frames) == expected


def test_native_4k_frame_pipe(tmp_path):
    frame = io.BytesIO()
    Image.new("RGB", (3840, 2160), "#102444").save(frame, format="JPEG")
    output = tmp_path / "native-4k.mp4"

    async def encode():
        async with jpeg_encoder(output, fps=60, preset="slow", crf=16) as pipe:
            for _ in range(6):
                pipe.write(frame.getvalue())
                await pipe.drain()

    asyncio.run(encode())
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=codec_name,width,height,avg_frame_rate,pix_fmt,color_space,nb_frames",
        "-of", "json", str(output),
    ])
    assert json.loads(probe)["streams"] == [{
        "codec_name": "h264", "width": 3840, "height": 2160,
        "pix_fmt": "yuv420p", "color_space": "bt709", "avg_frame_rate": "60/1",
        "nb_frames": "6",
    }]
