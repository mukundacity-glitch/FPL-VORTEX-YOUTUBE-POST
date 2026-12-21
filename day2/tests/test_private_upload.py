import hashlib
import json
from types import SimpleNamespace

import pytest

from day2.private_upload import UploadError, upload


CHANNEL = "UC" + "c" * 22
VIDEO_ID = "Aabcdefghij"


class Service:
    def __init__(self, expected=CHANNEL):
        self.channel = expected
        self.inserted = []
        self.visibility = "private"
        self.fail = False
        self.history = []
        self.names = {}

    def channels(self):
        return SimpleNamespace(list=lambda **kw: SimpleNamespace(execute=lambda **kw:
            {"items": [{"id": self.channel,
                        "contentDetails": {"relatedPlaylists": {"uploads": "list"}}}]}))

    def playlistItems(self):
        return SimpleNamespace(list=lambda **kw: SimpleNamespace(execute=lambda **kw:
            {"items": [{"contentDetails": {"videoId": x}} for x in self.history]}))

    def videos(self):
        def read(**kwargs):
            return SimpleNamespace(execute=lambda **kw: {"items": [
                {"id": i, "snippet": self.names[i],
                 "status": {"privacyStatus": self.visibility, "uploadStatus": "processed"}}
                for i in kwargs["id"].split(",") if i in self.names
            ]})

        def insert(**kwargs):
            def next_chunk(**_):
                if self.fail:
                    raise RuntimeError("private authentication data must not be printed")
                self.names[VIDEO_ID] = {**kwargs["body"]["snippet"], "channelId": self.channel}
                self.history.append(VIDEO_ID)
                return None, {"id": VIDEO_ID}
            self.inserted.append(kwargs)
            return SimpleNamespace(next_chunk=next_chunk)
        return SimpleNamespace(list=read, insert=insert)


@pytest.fixture
def files(tmp_path):
    video = tmp_path / "review.mp4"
    video.write_bytes(b"isolated test image placeholder")
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({
        "kind": "day2_private_render", "draft_only": True, "can_publish": False,
        "width": 3840, "height": 2160, "fps": 30, "gameweek": 17, "scenes": 6,
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
    }))
    return video, receipt, tmp_path / "ledger.json"


def go(service, files):
    return upload(service, *files, CHANNEL, str)


def test_private_upload_pins_exact_artifact_and_never_notifies(files):
    remote = Service()
    result = go(remote, files)
    assert result["status"] == "private_upload_verified"
    request = remote.inserted[0]
    assert request["body"]["status"]["privacyStatus"] == "private"
    assert request["notifySubscribers"] is False
    assert request["media_body"] == str(files[0])
    assert go(remote, files)["video_id"] == VIDEO_ID
    files[2].unlink()
    assert go(remote, files)["video_id"] == VIDEO_ID  # remote reconciliation even if local state lost
    assert len(remote.inserted) == 1


@pytest.mark.parametrize("case", ["wrong channel", "modified render"])
def test_refuses_wrong_destination_or_mutation(files, case):
    remote = Service("UC" + "d" * 22 if case == "wrong channel" else CHANNEL)
    if case == "modified render":
        files[0].write_bytes(b"unexpected file")
    with pytest.raises(UploadError, match="CHANNEL_MISMATCH|RENDER_CHECKSUM_MISMATCH"):
        go(remote, files)
    assert not remote.inserted and not files[2].exists()


def test_uncertain_insert_remains_fail_closed_with_safe_error(files):
    remote = Service()
    remote.fail = True
    with pytest.raises(UploadError, match="^PRIVATE_UPLOAD_FAILED$"):
        go(remote, files)
    with pytest.raises(UploadError, match="DO_NOT_RETRY_BLIND"):
        go(remote, files)
    assert len(remote.inserted) == 1


def test_public_readback_is_never_reported_as_success_and_never_reinserts(files):
    remote = Service()
    remote.visibility = "unlisted"
    for _ in range(2):
        with pytest.raises(UploadError, match="NOT_PRIVATE"):
            go(remote, files)
    assert json.loads(files[2].read_text())["status"] == "verification_pending"
    assert len(remote.inserted) == 1
