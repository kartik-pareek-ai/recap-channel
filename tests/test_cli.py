import os

from src import cli


def test_parse_args_defaults():
    args = cli.parse_args([])
    assert args.count == 1
    assert args.dry_run is False
    assert args.language == "en"
    assert args.min_duration == 1200


def test_parse_args_manual():
    args = cli.parse_args(["--source", "manga_explained", "--dry-run", "--count", "2", "--privacy", "unlisted"])
    assert args.source == "manga_explained"
    assert args.dry_run is True
    assert args.count == 2
    assert args.privacy == "unlisted"


def test_prepare_cookies_file_from_content(tmp_path):
    os.environ["COOKIES_CONTENT"] = "a\nb\nc\n"
    p = cli.prepare_cookies_file()
    assert p and os.path.exists(p)
    assert open(p).read() == "a\nb\nc\n"
    os.environ.pop("COOKIES_CONTENT", None)


def test_build_credentials_missing_raises():
    for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        os.environ.pop(k, None)
    try:
        cli.build_credentials()
    except SystemExit as e:
        assert "Missing" in str(e)
    else:
        raise AssertionError("expected SystemExit")
