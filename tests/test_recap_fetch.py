import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import tools.phone.recap_fetch as rf


def _ok(cmd, *a, **k):
    r = MagicMock()
    r.returncode = 0
    r.stdout = ""
    r.stderr = ""
    return r


def _fail_uploads(cmd, *a, **k):
    r = MagicMock()
    r.returncode = 0
    r.stdout = ""
    r.stderr = ""
    if "upload" in (cmd or []):
        r.returncode = 1
        r.stderr = "upload boom"
    return r


def test_find_pending_upload_detects_pair(tmp_path):
    mp4 = tmp_path / "v.mp4"
    sidecar = tmp_path / "v.json"
    mp4.write_bytes(b"x")
    sidecar.write_text(json.dumps({"id": "v"}))
    assert rf.find_pending_upload(tmp_path) == (mp4, sidecar)


def test_find_pending_upload_none_when_missing(tmp_path):
    (tmp_path / "v.mp4").write_bytes(b"x")
    assert rf.find_pending_upload(tmp_path) is None


def test_main_pending_success_cleans_storage(tmp_path, monkeypatch):
    wd = tmp_path / "phone_downloads"
    wd.mkdir()
    (wd / "v.mp4").write_bytes(b"x")
    (wd / "v.json").write_text(json.dumps({"id": "v"}))
    monkeypatch.setattr(rf, "WORK_DIR", wd)
    monkeypatch.setattr(rf.time, "sleep", lambda x: None)
    monkeypatch.setattr(subprocess, "run", _ok)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "token\n")
    rc = rf.main()
    assert rc == 0
    assert not any(wd.iterdir())


def test_main_pending_failure_keeps_files(tmp_path, monkeypatch, capsys):
    wd = tmp_path / "phone_downloads"
    wd.mkdir()
    (wd / "v.mp4").write_bytes(b"x")
    (wd / "v.json").write_text(json.dumps({"id": "v"}))
    monkeypatch.setattr(rf, "WORK_DIR", wd)
    monkeypatch.setattr(rf.time, "sleep", lambda x: None)
    monkeypatch.setattr(subprocess, "run", _fail_uploads)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "token\n")
    rc = rf.main()
    assert rc == 1
    assert (wd / "v.mp4").exists()
    assert (wd / "v.json").exists()
    out = capsys.readouterr().out
    assert "will be retried next run" in out