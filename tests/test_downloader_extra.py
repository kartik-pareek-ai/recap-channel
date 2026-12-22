from src import downloader


def test_build_download_command_format_and_cap():
    cmd = downloader.build_download_command("https://youtu.be/x")
    assert "-f" in cmd
    assert cmd[cmd.index("-f") + 1] == downloader.DEFAULT_FORMAT
    assert "--merge-output-format" in cmd
    assert cmd[cmd.index("--merge-output-format") + 1] == "mp4"
    assert "-S" in cmd
    assert cmd[cmd.index("-S") + 1] == "res:1080"
    assert "--extractor-args" in cmd
    assert "youtube:fetch_pot=always" in cmd


def test_build_download_command_fallback_format():
    cmd = downloader.build_download_command("u", format_str=downloader.FALLBACK_FORMAT)
    assert cmd[cmd.index("-f") + 1] == downloader.FALLBACK_FORMAT


def test_audio_is_valid_true():
    # probe returns valid channels/duration
    with __import__("unittest").mock.patch("src.downloader.probe_audio", return_value={"channels": 2, "duration": 10.0}):
        assert downloader.audio_is_valid("x.mp4") is True


def test_audio_is_valid_false_bad_channels():
    with __import__("unittest").mock.patch("src.downloader.probe_audio", return_value={"channels": 42, "duration": 10.0}):
        assert downloader.audio_is_valid("x.mp4") is False


def test_audio_is_valid_false_zero_duration():
    with __import__("unittest").mock.patch("src.downloader.probe_audio", return_value={"channels": 2, "duration": 0}):
        assert downloader.audio_is_valid("x.mp4") is False