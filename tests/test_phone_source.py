import json
import os
import tempfile
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

from src import channels, pipeline, state as state_mod


def _write_meta(d, license_value="Creative Commons Attribution license (reuse allowed)",
                channel=None):
    if channel is None:
        channel = channels.DEFAULT_CHANNELS[0]["name"]
    meta = {
        "id": "phone1",
        "url": "https://www.youtube.com/watch?v=phone1",
        "title": "Phone Title",
        "channel": channel,
        "credit": "@Credit",
        "license": license_value,
        "duration": 1500,
        "description": "desc",
        "tags": ["t"],
    }
    path = os.path.join(d, "sidecar.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return path


def test_sidecar_permission_channel_allows_owned_sidecar():
    meta = {"license": None, "channel": "TOHID EXPLAIN",
            "channel_id": "UCAU_YnLXXQOAVljYHh-ygRA"}
    assert pipeline.check_sidecar_license(meta) is True
    bad = {"license": None, "channel": "TOHID EXPLAIN", "channel_id": "UCother"}
    assert pipeline.check_sidecar_license(bad) is False


def test_run_pipeline_local_mode_permission_uploads_hindi():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    source_path = os.path.join(d, "source.mp4")
    with open(source_path, "wb") as f:
        f.write(b"fake")
    meta = {
        "id": "hi9",
        "url": "https://www.youtube.com/watch?v=hi9",
        "title": "हिंदी कहानी",
        "channel": "TOHID EXPLAIN",
        "channel_id": "UCAU_YnLXXQOAVljYHh-ygRA",
        "credit": "@TohidExplain",
        "license": None,
        "reuse": "permission",
        "duration": 1500,
        "description": "desc",
        "tags": ["manga"],
    }
    meta_path = os.path.join(d, "sidecar.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    captured = {}

    def fake_upload(service, path, title, description_text, **kw):
        captured["title"] = title
        captured["description"] = description_text
        captured["language"] = kw.get("language")
        return "HI9UP"

    with patch("src.pipeline.processor.process_video", return_value="/tmp/final.mp4"), \
         patch("src.pipeline.youtube_api.upload_video", side_effect=fake_upload), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "source_file": source_path,
            "source_meta": meta_path,
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "privacy": "private",
        })
    assert summary["uploaded"] == 1
    assert captured["title"] == "हिंदी कहानी | Anime Recap Vault"
    low = captured["description"].lower()
    assert "credit: @tohidexplain" in low
    assert "creative commons" not in low
    assert "http" not in low
    assert captured["language"] == "hi"


def test_sidecar_license_check():
    ch_name = channels.DEFAULT_CHANNELS[0]["name"]
    assert pipeline.check_sidecar_license(
        {"license": "Creative Commons Attribution license (reuse allowed)", "channel": ch_name}) is True
    assert pipeline.check_sidecar_license(
        {"license": "Standard YouTube License", "channel": ch_name}) is False
    assert pipeline.check_sidecar_license({"license": None, "channel": ch_name}) is True
    # unknown channel with non-CC license fails
    assert pipeline.check_sidecar_license(
        {"license": "Standard YouTube License", "channel": "Unknown Channel"}) is False
    # aliases exist
    assert pipeline.sidecar_license_ok({"license": "Creative Commons Attribution license (reuse allowed)",
                                       "channel": ch_name}) is True


def test_weekly_guard_refuses_second_upload():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    st = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    st.record_upload({
        "source_video_id": "prev",
        "license_check_date": datetime.now(timezone.utc).isoformat(),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    })
    st.save()

    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v1", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None):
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
    assert any("Weekly upload limit" in f for f in summary["failures"])


def test_weekly_guard_allows_dry_run():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    st = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    st.record_upload({
        "source_video_id": "prev",
        "license_check_date": datetime.now(timezone.utc).isoformat(),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    })
    st.save()

    ch = channels.DEFAULT_CHANNELS[0]
    vids = [{"id": "v1", "title": "T", "description": "d", "tags": ["t"],
             "category_id": "24", "duration": 1500, "channel_title": "Src",
             "published_at": "2025-01-01T00:00:00Z"}]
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
    assert summary["dry_run"] is True
    assert summary["picked"] == 1


def test_run_pipeline_local_mode_uploads():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    source_path = os.path.join(d, "source.mp4")
    with open(source_path, "wb") as f:
        f.write(b"fake")
    meta_path = _write_meta(d)
    ch = channels.DEFAULT_CHANNELS[0]

    with patch("src.pipeline.processor.process_video", return_value="/tmp/final.mp4"), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UPP"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "source_file": source_path,
            "source_meta": meta_path,
            "count": 1,
            "dry_run": False,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "privacy": "public",
        })
    assert summary["uploaded"] == 1
    assert summary["uploads"][0]["uploaded_video_id"] == "UPP"
    st2 = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    assert st2.is_uploaded("phone1")


def test_run_pipeline_local_mode_dry_run():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    source_path = os.path.join(d, "source.mp4")
    with open(source_path, "wb") as f:
        f.write(b"fake")
    meta_path = _write_meta(d)
    summary = pipeline.run_pipeline({
        "service": MagicMock(),
        "state_dir": st_dir,
        "out_dir": os.path.join(d, "dl"),
        "source_file": source_path,
        "source_meta": meta_path,
        "count": 1,
        "dry_run": True,
        "min_duration": 1200,
        "max_duration": 14400,
        "privacy": "public",
    })
    assert summary["dry_run"] is True
    assert summary["picked"] == 1
    assert summary["uploaded"] == 0


def test_run_pipeline_local_mode_bad_license():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    source_path = os.path.join(d, "source.mp4")
    with open(source_path, "wb") as f:
        f.write(b"fake")
    meta_path = _write_meta(d, license_value="Standard YouTube License",
                            channel="Unknown Channel")
    summary = pipeline.run_pipeline({
        "service": MagicMock(),
        "state_dir": st_dir,
        "out_dir": os.path.join(d, "dl"),
        "source_file": source_path,
        "source_meta": meta_path,
        "count": 1,
        "dry_run": False,
            "upload_weekday": 3,
        "min_duration": 1200,
        "max_duration": 14400,
        "privacy": "public",
    })
    assert summary["uploaded"] == 0
    assert any("sidecar license" in f or "not CC BY" in f for f in summary["failures"])


def test_force_bypasses_weekly_and_day_guards_local():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    st = state_mod.State(os.path.join(st_dir, "seen.json"), os.path.join(st_dir, "uploads.json"))
    st.record_upload({
        "source_video_id": "prev",
        "license_check_date": datetime.now(timezone.utc).isoformat(),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    })
    st.save()
    source_path = os.path.join(d, "source.mp4")
    with open(source_path, "wb") as f:
        f.write(b"fake")
    meta_path = _write_meta(d)
    with patch("src.pipeline.processor.process_video", return_value="/tmp/final.mp4"), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UPP"), \
         patch("src.pipeline.youtube_api.set_thumbnail", return_value=None), \
         patch("src.pipeline.youtube_api.post_comment", return_value=None):
        summary = pipeline.run_pipeline({
            "service": MagicMock(),
            "state_dir": st_dir,
            "out_dir": os.path.join(d, "dl"),
            "source_file": source_path,
            "source_meta": meta_path,
            "count": 1,
            "dry_run": False,
            "force": True,
            "upload_weekday": 3,
            "min_duration": 1200,
            "max_duration": 14400,
            "privacy": "public",
        })
    assert summary["uploaded"] == 1
