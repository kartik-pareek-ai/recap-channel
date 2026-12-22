from src import processor


def test_concat_command_copy():
    cmd = processor.build_concat_command(["a.mp4", "b.mp4"], "out.mp4")
    assert "-f" in cmd and cmd[cmd.index("-f") + 1] == "concat"
    assert "-safe" in cmd
    assert "-c" in cmd
    assert cmd[cmd.index("-c") + 1] == "copy"


def test_concat_command_reencode():
    cmd = processor.build_concat_command(["a.mp4", "b.mp4"], "out.mp4", mode="reencode")
    assert "-c:v" in cmd
    assert cmd[cmd.index("-c:a") + 1] == "aac"
    assert cmd[cmd.index("-ac") + 1] == "2"
    assert cmd[cmd.index("-ar") + 1] == "44100"