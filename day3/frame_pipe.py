"""Feed native-resolution browser captures to FFmpeg with bounded buffering."""
import asyncio
import math
from contextlib import asynccontextmanager


def frame_spans(sample_times, fps: int, frames: int) -> list[int]:
    # Quantize boundaries on the output grid. The last sample holds to the end.
    boundaries = [min(frames, max(0, math.floor(float(t) * fps + .5))) for t in sample_times]
    if not boundaries or boundaries[0] != 0 or boundaries != sorted(boundaries):
        raise ValueError("Frame samples must start at zero and be ordered")
    return [end - start for start, end in zip(boundaries, [*boundaries[1:], frames])]


@asynccontextmanager
async def jpeg_encoder(path, *, fps, preset, crf):
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-y", "-v", "error",
        "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "pipe:0",
        "-an", "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-c:v", "libx264", "-preset", str(preset), "-crf", str(crf), "-threads", "4",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(path),
        stdin=asyncio.subprocess.PIPE,
    )
    try:
        yield process.stdin
        process.stdin.close()
        if await process.wait():
            raise RuntimeError("FFmpeg failed encoding streamed Day 3 frames")
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
