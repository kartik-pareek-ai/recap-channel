import os
import tempfile
from unittest.mock import patch, MagicMock

from src import channels, pipeline, state as state_mod


def test_run_pipeline_uploads_and_records():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v1", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value=None), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UP1"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 1
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert "v1" in st2.seen
    assert st2.is_uploaded("v1")


def test_run_pipeline_failure_marks_seen():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v2", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.download", side_effect=RuntimeError("boom")):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 0
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert "v2" in st2.seen


def test_run_pipeline_retries_after_failure():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v3", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.download", side_effect=[RuntimeError("boom"), "/tmp/fake.mp4"]), \
         patch("src.pipeline.processor.process_video", return_value=None), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UP3"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 1


def test_run_pipeline_license_none_allowlisted_accepted():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v4", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value=None), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UP4"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        # patch fetch_info to return license None
        with patch("src.pipeline.downloader.fetch_info", return_value={"license": None}):
            summary = pipeline.run_pipeline({
                "service": MagicMock(),
                "source_keys": [ch["key"]],
                "language": "en",
                "count": 1,
                "dry_run": False,
                "upload_weekday": 3,
                "min_duration": 1200,
                "max_duration": 14400,
                "state_dir": st_dir,
                "out_dir": os.path.join(d, "dl"),
                "cookies_file": None,
                "privacy": "public",
            })
    assert summary["uploaded"] == 1


def test_run_pipeline_license_none_unknown_skipped():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    # unknown channel
    ch = {"key": "unknown", "name": "Unknown", "handle": "unknown", "language": "en"}
    vids = [{"id": "v5", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", return_value={"license": None}):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": None,
            "language": "en",
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 0
