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
         patch("src.pipeline.downloader.fetch_info", return_value={"license": "Creative Commons Attribution license (reuse allowed)"}), \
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
         patch("src.pipeline.downloader.fetch_info", return_value={"license": "Creative Commons Attribution license (reuse allowed)"}), \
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
         patch("src.pipeline.downloader.fetch_info", return_value={"license": "Creative Commons Attribution license (reuse allowed)"}), \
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


def test_evaluate_license_gate_cc_by_is_strict():
    ch = channels.DEFAULT_CHANNELS[0]
    info = {"license": "Standard YouTube License"}
    allowed, _ = pipeline.evaluate_license_gate(info["license"], ch, info=info)
    assert allowed is False
    allowed, _ = pipeline.evaluate_license_gate(
        "Creative Commons Attribution license (reuse allowed)", ch, info=info)
    assert allowed is True


def test_evaluate_license_gate_permission_skips_cc_by_but_checks_owner():
    ch = channels.find_channel("tohid_explain")
    owned = {"license": None, "channel_id": "UCAU_YnLXXQOAVljYHh-ygRA"}
    allowed, reason = pipeline.evaluate_license_gate(None, ch, info=owned)
    assert allowed is True
    assert "permission" in reason.lower()
    other = {"license": None, "channel_id": "UCsomebodyelse"}
    allowed, reason = pipeline.evaluate_license_gate(None, ch, info=other)
    assert allowed is False
    assert "belong" in reason.lower()


def test_run_pipeline_permission_channel_uploads_with_credit_description():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.find_channel("tohid_explain")
    vids = [{"id": "hi1", "title": "हिंदी रिकैप", "description": "d", "tags": ["manga"],
             "category_id": "24", "duration": 1500, "channel_title": "TOHID EXPLAIN",
             "published_at": "2025-01-01T00:00:00Z"}]
    captured = {}

    def fake_upload(service, path, title, description_text, **kw):
        captured["title"] = title
        captured["description"] = description_text
        captured["language"] = kw.get("language")
        return "HIUP"

    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", return_value={
             "license": None, "channel_id": "UCAU_YnLXXQOAVljYHh-ygRA"}), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value=None), \
         patch("src.pipeline.youtube_api.upload_video", side_effect=fake_upload), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "source_keys": [ch["key"]],
            "language": "all",
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "cookies_file": None,
            "privacy": "private",
        })
    assert summary["uploaded"] == 1
    assert captured["title"] == "हिंदी रिकैप | Anime Recap Vault"
    low = captured["description"].lower()
    assert "credit: @tohidexplain" in low
    assert "creative commons" not in low
    assert "cc by" not in low
    assert "http" not in low
    assert captured["language"] == "hi"
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    manifest = st2.manifest[0]
    assert manifest["reuse"] == "permission"
    assert manifest["source_video_id"] == "hi1"
    assert manifest["channel_handle"] == "TohidExplain"
    assert "Give me credit" in manifest["permission_text"]
    assert manifest["permission_check_date"] == "2026-12-23"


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
