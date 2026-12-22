import os
import tempfile
import random

from unittest.mock import patch, MagicMock

from src import pipeline, state as state_mod, channels


def _fake_video(vid, dur=1500):
    return {
        "id": vid,
        "title": f"Title {vid}",
        "description": "desc",
        "tags": ["t"],
        "category_id": "24",
        "duration": dur,
        "channel_title": "Src",
        "published_at": "2025-01-01T00:00:00Z",
    }


def test_build_candidates_filters_duration_and_seen():
    d = tempfile.mkdtemp()
    st = state_mod.State(os.path.join(d, "seen.json"), os.path.join(d, "uploads.json"))
    st.mark_seen("seen1")
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [_fake_video("a", 1500), _fake_video("short", 60), _fake_video("seen1", 1500), _fake_video("long", 5000)]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids):
        pool = pipeline.build_candidates(MagicMock(), [ch], st, 1200, 14400)
    ids = {v["id"] for v in pool}
    assert "a" in ids
    assert "long" in ids
    assert "short" not in ids
    assert "seen1" not in ids


def test_run_pipeline_dry_run_does_not_upload():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [_fake_video("v1", 1500)]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": True,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 0
    assert summary["dry_run"] is True
    assert summary["picked"] == 1
    # state not mutated for dry run
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert "v1" not in st2.seen


def test_run_pipeline_uploads_and_records():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [_fake_video("v2", 1500)]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", return_value={"license": "Creative Commons Attribution license (reuse allowed)"}), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value="/tmp/fake_final.mp4"), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UP1"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": False,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 1
    assert summary["uploads"][0]["uploaded_video_id"] == "UP1"
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert st2.is_uploaded("v2")
    assert st2.is_seen("v2")


def test_run_pipeline_failure_marks_seen():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [_fake_video("v3", 1500)]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", return_value={"license": "Creative Commons Attribution license (reuse allowed)"}), \
         patch("src.pipeline.downloader.download", side_effect=RuntimeError("boom")):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "en",
            "count": 1,
            "dry_run": False,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "public",
        })
    assert summary["uploaded"] == 0
    assert len(summary["failures"]) == 1
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert "v3" in st2.seen
    assert not st2.is_uploaded("v3")
