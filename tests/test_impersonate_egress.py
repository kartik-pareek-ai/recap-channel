import os
import tempfile
from unittest.mock import patch, MagicMock

from src import channels, pipeline


def test_multi_candidate_metadata_retry():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    vids = [
        {"id": "v1", "title": "T1", "description": "d", "tags": ["t"],
         "category_id": "24", "duration": 1500, "channel_title": "Src",
         "published_at": "2025-01-01T00:00:00Z"},
        {"id": "v2", "title": "T2", "description": "d", "tags": ["t"],
         "category_id": "24", "duration": 1500, "channel_title": "Src",
         "published_at": "2025-01-01T00:00:00Z"},
    ]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", side_effect=[{"license": "Creative Commons Attribution license (reuse allowed)"}, RuntimeError("boom"), {"license": "Creative Commons Attribution license (reuse allowed)"}]), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value=None), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UPX"), \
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
