import json
import os
import tempfile

from src.state import State


def test_load_defaults_when_missing():
    d = tempfile.mkdtemp()
    st = State(os.path.join(d, "seen.json"), os.path.join(d, "uploads.json"))
    assert st.seen == set()
    assert st.uploads == []


def test_mark_seen_and_save_reload():
    d = tempfile.mkdtemp()
    sp, up = os.path.join(d, "seen.json"), os.path.join(d, "uploads.json")
    st = State(sp, up)
    st.mark_seen("abc")
    st.save()
    st2 = State(sp, up)
    assert "abc" in st2.seen


def test_record_upload_and_duplicate_guard():
    d = tempfile.mkdtemp()
    sp, up = os.path.join(d, "seen.json"), os.path.join(d, "uploads.json")
    st = State(sp, up)
    st.record_upload({"source_video_id": "v1", "uploaded_video_id": "u1"})
    assert st.is_uploaded("v1")
    assert st.is_seen("v1")
    st.save()
    data = json.load(open(up))
    assert data[0]["source_video_id"] == "v1"


def test_corrupt_file_returns_default():
    d = tempfile.mkdtemp()
    sp = os.path.join(d, "seen.json")
    with open(sp, "w") as f:
        f.write("{bad")
    st = State(sp, os.path.join(d, "uploads.json"))
    assert st.seen == set()
