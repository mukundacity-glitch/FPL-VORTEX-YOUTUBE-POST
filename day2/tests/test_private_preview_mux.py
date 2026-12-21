import json
import math
import shutil
import subprocess
import wave
from array import array

from PIL import Image
import pytest

from day2 import private_preview as preview


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                    reason="FFmpeg integration dependencies unavailable")
def test_multi_scene_narration_uses_one_timeline(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "WIDTH", 128)
    monkeypatch.setattr(preview, "HEIGHT", 72)

    class Card:
        def draw(self, color, at):
            return Image.new("RGB", (128, 72), color)

    # Distinct sample-aligned bursts in each take let us detect lost samples
    # or AAC priming accumulated at scene joins.
    rate = preview.AUDIO_RATE
    length = (101111, 113391, 106735)
    inputs = []
    for i, n in enumerate(length):
        path = tmp_path / f"voice{i}.wav"
        samples = array("h", [0]) * n
        for k in (12000, n - 17000):
            for j in range(k, k + 6400):
                samples[j] = round(10000 * math.sin(2 * math.pi * (450+i*135) * (j-k)/rate))
        with wave.open(str(path), "wb") as file:
            file.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            file.writeframes(samples.tobytes())
        inputs.append(path)
    result = tmp_path / "review.mp4"
    preview.render(Card(), ["red","blue","green"], inputs, result)

    streams = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-show_streams","-of","json",str(result),
    ]))["streams"]
    frames = [math.ceil((n/rate+.5)*preview.FPS) for n in length]
    assert [s["codec_name"] for s in streams] == ["h264", "aac"]
    assert int(streams[0]["nb_frames"]) == sum(frames)
    assert abs(float(streams[0]["duration"])-float(streams[1]["duration"])) < .025
    audio = array("h")
    audio.frombytes(subprocess.check_output([
        "ffmpeg","-v","error","-xerror","-i",str(result),"-map","0:a:0",
        "-ac","1","-ar",str(rate),"-f","s16le","-",
    ]))
    offset = 0
    for i, n in enumerate(length):
        low = offset + 11000
        onset = next(k for k in range(low, low+2000) if abs(audio[k]) > 2000)
        assert abs(onset-(offset+12000)) < 48
        offset += frames[i]*rate//preview.FPS
