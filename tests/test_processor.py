from unittest.mock import patch

from src import processor


def test_watermark_command_audio_copy():
    cmd = processor.build_watermark_command("in.mp4", "out.mp4")
    assert "-map" in cmd
    assert cmd[cmd.index("-map") + 1] == "0:v:0"
    assert "0:a:0?" in cmd
    assert "-ignore_unknown" in cmd
    assert "-c:a" in cmd
    assert cmd[cmd.index("-c:a") + 1] == "copy"


def test_watermark_command_fallback_aac():
    cmd = processor.build_watermark_command("in.mp4", "out.mp4", audio="aac")
    assert cmd[cmd.index("-c:a") + 1] == "aac"
    assert cmd[cmd.index("-ac") + 1] == "2"
    assert cmd[cmd.index("-ar") + 1] == "44100"


def test_watermark_command_video_only():
    cmd = processor.build_watermark_command("in.mp4", "out.mp4", audio="none")
    assert "-an" in cmd
    assert "-c:a" not in cmd


def test_watermark_command_aliases():
    for name in ("build_watermark_cmd", "watermark_command", "watermark_cmd",
                 "build_ffmpeg_command"):
        fn = getattr(processor, name)
        cmd = fn("in.mp4", "out.mp4")
        assert "-ignore_unknown" in cmd


def test_add_watermark_falls_back_to_video_only():
    calls = []

    def fake_run(cmd):
        calls.append(list(cmd))
        if len(calls) < 3:
            raise RuntimeError("boom")

    with patch("src.processor._run", side_effect=fake_run):
        processor.add_watermark("in.mp4", "out.mp4")
    assert len(calls) == 3
    # first tries copy, second aac, third video-only
    assert calls[0][calls[0].index("-c:a") + 1] == "copy"
    assert calls[1][calls[1].index("-c:a") + 1] == "aac"
    assert "-an" in calls[2]


def test_add_watermark_raises_when_all_fail():
    with patch("src.processor._run", side_effect=RuntimeError("boom")):
        try:
            processor.add_watermark("in.mp4", "out.mp4")
        except RuntimeError:
            pass
        else:
            raise AssertionError("expected RuntimeError")
