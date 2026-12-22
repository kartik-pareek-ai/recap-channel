from unittest.mock import patch, MagicMock
import tempfile, os

from src import downloader, pipeline, state as state_mod, channels


def test_impersonate_option_builder():
    cmd = downloader.build_download_command("https://youtu.be/x")
    assert "--impersonate" in cmd
    assert cmd[cmd.index("--impersonate") + 1] == downloader.IMPERSONATE_CLIENT
    assert downloader.build_impersonate_args() == ["--impersonate", "chrome"]


def test_client_fallback_order():
    assert downloader.CLIENT_FALLBACKS[0] == "web,tv_simply"
    assert downloader.CLIENT_FALLBACKS[1] == "web"
    assert downloader.get_client_fallbacks() == downloader.CLIENT_FALLBACKS


def test_stale_cookie_detection():
    assert downloader.is_stale_cookies_error("The provided YouTube account cookies are no longer valid.") is True
    assert downloader.is_stale_cookies_error("Sign in to confirm you're not a bot.") is False


def test_cookies_first_egress_order():
    assert pipeline.egress_fallback_chain(cookies_file="cookies.txt") == ["cookies", "direct"]
    assert pipeline.egress_fallback_chain(cookies_file=None) == ["direct"]
    assert pipeline.egress_modes(cookies_file="cookies.txt")[0] == "cookies"


def test_multi_candidate_metadata_retry():
    d = tempfile.mkdtemp()
    st_dir = os.path.join(d, "state")
    os.makedirs(st_dir)
    ch = channels.DEFAULT_CHANNELS[0]
    from tests.test_pipeline import _fake_video
    vids = [_fake_video("m1", 1500), _fake_video("m2", 1500), _fake_video("ok1", 1500)]
    with patch("src.pipeline.youtube_api.list_channel_videos", return_value=vids), \
         patch("src.pipeline.random.shuffle", side_effect=lambda x: None), \
         patch("src.pipeline.downloader.fetch_info", side_effect=[{"license": "Creative Commons Attribution license (reuse allowed)"}, RuntimeError("boom"), RuntimeError("boom"), {"license": "Creative Commons Attribution license (reuse allowed)"}]), \
         patch("src.pipeline.downloader.download", return_value="/tmp/fake.mp4"), \
         patch("src.pipeline.processor.process_video", return_value="/tmp/fake_final.mp4"), \
         patch("src.pipeline.youtube_api.upload_video", return_value="UPX"), \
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
