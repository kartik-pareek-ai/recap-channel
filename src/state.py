"""Persistent state: seen video ids + upload log.

Files are JSON. Writes are atomic (temp file + rename) so a crash mid-write
does not corrupt the state file.
"""

import json
import os
import tempfile


def _load(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data
    except (json.JSONDecodeError, OSError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class State:
    def __init__(self, seen_path, uploads_path, manifest_path=None):
        self.seen_path = seen_path
        self.uploads_path = uploads_path
        if manifest_path is None:
            manifest_path = os.path.join(os.path.dirname(os.path.abspath(seen_path)), "manifest.json")
        self.manifest_path = manifest_path
        self.seen = set(_load(seen_path, []))
        raw = _load(uploads_path, [])
        self.uploads = raw if isinstance(raw, list) else []
        mraw = _load(manifest_path, [])
        self.manifest = mraw if isinstance(mraw, list) else []

    def is_seen(self, video_id):
        return video_id in self.seen

    def is_uploaded(self, source_video_id):
        return any(u.get("source_video_id") == source_video_id for u in self.uploads)

    def mark_seen(self, video_id):
        self.seen.add(video_id)

    def record_upload(self, entry):
        self.uploads.append(entry)
        self.seen.add(entry["source_video_id"])

    def record_manifest(self, entry):
        self.manifest.append(entry)

    def save(self):
        _save(self.seen_path, sorted(self.seen))
        _save(self.uploads_path, self.uploads)
        _save(self.manifest_path, self.manifest)

    def uploaded_ids(self):
        return {u.get("source_video_id") for u in self.uploads}
