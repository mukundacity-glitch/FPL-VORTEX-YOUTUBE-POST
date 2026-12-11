from unittest.mock import Mock

import pytest

from day3.publish_private import _find_episode


def _channel(tags):
    youtube = Mock()
    youtube.playlistItems.return_value.list.return_value.execute.side_effect = [
        {"items": [], "nextPageToken": "older"},
        {"items": [{"contentDetails": {"videoId": "draft"}}]},
    ]
    youtube.videos.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "draft", "snippet": {"tags": tags}}],
    }
    return youtube


def test_existing_draft_requires_the_same_episode_and_media():
    youtube = _channel(["episode", "media"])
    assert _find_episode(youtube, "uploads", "episode", "media") == "draft"
    assert youtube.playlistItems.return_value.list.call_args.kwargs["pageToken"] == "older"


def test_episode_with_different_media_blocks_a_duplicate():
    with pytest.raises(RuntimeError, match="different media"):
        _find_episode(_channel(["episode", "other"]), "uploads", "episode", "media")
