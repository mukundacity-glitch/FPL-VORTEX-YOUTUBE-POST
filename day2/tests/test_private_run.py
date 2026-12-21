from copy import deepcopy
import hashlib
import json

import pytest

from day2.private_run import _require_fresh_directory, verified_voices


@pytest.fixture
def takes(tmp_path):
    profile = {"voice": "en-GB-RyanNeural", "rate": "+7%"}
    voice = tmp_path / "01-buy-1-ryan.wav"
    voice.write_bytes(b"fixture audio bytes")
    text = hashlib.sha256(b"fixture narration").hexdigest()
    plan = {"speech_profile": profile, "cues": [{"audio_file": voice.name, "text_sha256": text}]}
    receipt = {"profile": profile, "files": [
        {"file": voice.name, "text_sha256": text, "sha256": hashlib.sha256(voice.read_bytes()).hexdigest(),
         "integrated_lufs": -18, "true_peak_dbtp": -2, "words": 2}
    ]}
    path = tmp_path / "ryan-audio-receipt.json"
    path.write_text(json.dumps(receipt))
    return plan, receipt, path, voice


def test_exact_approved_audio_receipt(takes):
    plan, _, path, voice = takes
    assert verified_voices(plan, path.parent) == [voice]
    changed = deepcopy(plan)
    changed["cues"][0]["text_sha256"] = "other"
    with pytest.raises(ValueError, match="exact dialogue"):
        verified_voices(changed, path.parent)
    voice.write_bytes(b"swapped audio")
    with pytest.raises(ValueError, match="checksum"):
        verified_voices(plan, path.parent)


@pytest.mark.parametrize("field,value", [("words", 0), ("integrated_lufs", -13), ("true_peak_dbtp", 0)])
def test_reject_broken_audio_receipt(takes, field, value):
    plan, receipt, path, _ = takes
    receipt["files"][0][field] = value
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="audio quality"):
        verified_voices(plan, path.parent)


def test_existing_outputs_cannot_be_reused(tmp_path):
    with pytest.raises(ValueError, match="new output"):
        _require_fresh_directory(tmp_path)
