import os
import tempfile
from unittest.mock import MagicMock

from src import youtube_api


def test_upload_video_sets_default_languages():
    service = MagicMock()
    req = MagicMock()
    service.videos().insert.return_value = req
    req.next_chunk.return_value = (None, {"id": "VID123"})

    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    try:
        vid = youtube_api.upload_video(
            service, path, "Title", "Desc",
            tags=["t"], category_id="24", privacy="public",
        )
    finally:
        os.remove(path)

    assert vid == "VID123"
    body = service.videos().insert.call_args.kwargs["body"]
    assert body["snippet"]["defaultLanguage"] == "en"
    assert body["snippet"]["defaultAudioLanguage"] == "en"


def test_upload_video_honours_language():
    service = MagicMock()
    req = MagicMock()
    service.videos().insert.return_value = req
    req.next_chunk.return_value = (None, {"id": "VIDHI"})

    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    try:
        vid = youtube_api.upload_video(
            service, path, "Title", "Desc", privacy="private", language="hi",
        )
    finally:
        os.remove(path)

    assert vid == "VIDHI"
    body = service.videos().insert.call_args.kwargs["body"]
    assert body["snippet"]["defaultLanguage"] == "hi"
    assert body["snippet"]["defaultAudioLanguage"] == "hi"
    assert body["status"]["privacyStatus"] == "private"
