#!/usr/bin/env python3
"""Fetch one allowed source video on the phone and upload it as a release asset.

Run from the repo root in Termux:
    python tools/phone/recap_fetch.py
"""

import base64
import json
import os
import random
import shutil
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import channels as ch_mod
from src.downloader import DEFAULT_FORMAT, is_cc_by_license, video_belongs_to_channel

REPO = "kartikkparik/recap-channel"
MIN_DURATION = 1200
MAX_DURATION = 14400
MAX_BYTES = int(1.8 * 1024 * 1024 * 1024)
WORK_DIR = ROOT / "phone_downloads"
MAX_CHANNEL_TRIES = 3
MAX_CANDIDATE_TRIES = 5

_ID_KEYS = {"id", "video_id", "source_video_id", "source_id", "youtube_id"}
_LINK_KEYS = {"url", "link", "source_url", "video_url", "webpage_url", "original_url"}
_CAPTION_KEYS = {"title", "caption", "name", "headline"}


def gh_api_raw(path):
    """Read a (possibly JSONL) file from the repo via the gh CLI."""
    try:
        out = subprocess.check_output(
            ["gh", "api", f"repos/{REPO}/contents/{path}"],
            text=True, stderr=subprocess.STDOUT,
        )
    except subprocess.CalledProcessError as e:
        print(f"  [warn] could not read {path}: {e.output.strip()}")
        return None
    try:
        payload = json.loads(out)
    except json.JSONDecodeError:
        return None
    content = payload.get("content")
    if not content:
        return None
    try:
        return base64.b64decode(content).decode("utf-8")
    except Exception:
        return None


def gh_api_json(path):
    raw = gh_api_raw(path)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _collect_tokens(obj, out):
    if isinstance(obj, list):
        if obj and all(isinstance(x, str) for x in obj):
            for x in obj:
                s = x.strip()
                if s:
                    out.add(s)
            return
        for x in obj:
            _collect_tokens(x, out)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in _ID_KEYS or k in _LINK_KEYS or k in _CAPTION_KEYS:
                if isinstance(v, str) and v.strip():
                    out.add(v.strip())
                elif isinstance(v, (int, float)):
                    out.add(str(v))
            _collect_tokens(v, out)
    elif isinstance(obj, str):
        s = obj.strip()
        if s:
            out.add(s)


def load_seen_ids():
    """Collect every video id, link and caption already stored in state files."""
    seen = set()
    json_paths = ("state/seen.json", "state/uploads.json", "state/manifest.json")
    for path in json_paths:
        data = gh_api_json(path)
        if data is not None:
            _collect_tokens(data, seen)
        local = ROOT / "state" / Path(path).name
        if local.exists():
            try:
                _collect_tokens(json.loads(local.read_text(encoding="utf-8")), seen)
            except Exception:
                pass
    jsonl_paths = ("state/uploaded.jsonl", "state/upload_log.jsonl")
    for path in jsonl_paths:
        text = gh_api_raw(path)
        if text is not None:
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    _collect_tokens(json.loads(line), seen)
                except json.JSONDecodeError:
                    seen.add(line)
        local = ROOT / "state" / Path(path).name
        if local.exists():
            try:
                for line in local.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        _collect_tokens(json.loads(line), seen)
                    except json.JSONDecodeError:
                        seen.add(line)
            except Exception:
                pass
    return seen


# Backwards-friendly aliases.
load_seen = load_seen_ids


def channel_url(c):
    if c.get("id"):
        base = f"https://www.youtube.com/channel/{c['id']}"
    else:
        handle = str(c.get("handle", "")).lstrip("@")
        base = f"https://www.youtube.com/@{handle}"
    return base + "/videos"


def video_url(vid):
    return f"https://www.youtube.com/watch?v={vid}"


def is_approved(c):
    try:
        return ch_mod.is_approved_source(c)
    except Exception:
        return False


def fetch_flat(url):
    import yt_dlp
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "ignoreerrors": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception as e:
            print(f"  [warn] could not list channel: {e}")
            return []
        if not info:
            return []
        return list(info.get("entries") or [])


def fetch_meta(vid):
    import yt_dlp
    url = video_url(vid)
    opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            return ydl.extract_info(url, download=False)
        except Exception as e:
            print(f"  [warn] metadata failed for {vid}: {e}")
            return None


def _retry(callable_fn, attempts=3, base_delay=2.0):
    last = None
    for i in range(max(1, attempts)):
        try:
            return callable_fn()
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                time.sleep(base_delay * (2 ** i))
    if last is not None:
        raise last
    return None


def pick_candidate():
    seen_ids = load_seen_ids()
    print(f"Loaded {len(seen_ids)} already-seen video ids.")
    allowed = list(ch_mod.get_channels("all"))
    random.shuffle(allowed)

    for channel in allowed[:MAX_CHANNEL_TRIES]:
        name = channel.get("name")
        print(f"Checking channel {name}...")
        entries = fetch_flat(channel_url(channel))
        candidates = []
        for e in entries:
            if not isinstance(e, dict):
                continue
            vid = e.get("id")
            if not vid:
                continue
            svid = str(vid)
            if svid in seen_ids:
                continue
            url = e.get("url") or video_url(svid)
            title = e.get("title") or ""
            if url in seen_ids or (title and title in seen_ids):
                continue
            dur = e.get("duration")
            if dur is None:
                continue
            if dur < MIN_DURATION or dur > MAX_DURATION:
                continue
            candidates.append((svid, e, dur))
        if not candidates:
            print(f"  no matching videos in {name}")
            continue

        random.shuffle(candidates)
        for vid, entry, dur in candidates[:MAX_CANDIDATE_TRIES]:
            print(f"  checking {entry.get('title', vid)} ({dur}s)...")
            info = fetch_meta(vid)
            if not info:
                continue
            duration = info.get("duration", dur)
            if duration is None or duration < MIN_DURATION or duration > MAX_DURATION:
                continue
            license_value = info.get("license")
            approved = is_approved(channel)
            reuse = ch_mod.reuse_type(channel)
            if reuse == "permission":
                if not video_belongs_to_channel(info, channel):
                    continue
            elif is_cc_by_license(license_value):
                pass
            elif license_value is None and approved:
                pass
            else:
                continue

            meta_title = info.get("title") or entry.get("title") or ""
            meta_url = info.get("webpage_url") or video_url(vid)
            if meta_title and meta_title in seen_ids:
                continue
            if meta_url in seen_ids:
                continue

            title = info.get("title") or entry.get("title") or ""
            description = info.get("description") or entry.get("description") or ""
            print(f"Picked video {title} ({duration}s)")
            return {
                "id": vid,
                "title": title,
                "duration": int(duration),
                "license": license_value,
                "description": description,
                "channel": channel.get("name"),
                "credit": channel.get("credit"),
                "channel_key": channel.get("key"),
                "channel_id": channel.get("id"),
                "channel_handle": channel.get("handle"),
                "language": channel.get("language"),
                "reuse": reuse,
                "permission_text": channel.get("permission_text"),
                "permission_check_date": channel.get("permission_check_date"),
                "url": video_url(vid),
            }

    return None


def download_video(cand, out_dir):
    vid = cand["id"]
    url = cand["url"]
    template = str(out_dir / f"{vid}.%(ext)s")

    def _run():
        cmd = [
            "yt-dlp",
            "--quiet",
            "--no-warnings",
            "-f", DEFAULT_FORMAT,
            "--no-playlist",
            "--merge-output-format", "mp4",
            "-o", template,
            "--print", "after_move:filepath",
            "-S", "res:1080",
            url,
        ]
        print("Downloading...")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if proc.returncode != 0:
            raise RuntimeError((proc.stderr or proc.stdout or "").strip()[-300:])
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        path = lines[-1].strip() if lines else None
        if not path or not os.path.exists(path):
            try:
                files = sorted(
                    (str(p) for p in out_dir.glob(f"{vid}*.mp4")),
                    key=os.path.getmtime, reverse=True,
                )
                if files:
                    path = files[0]
            except Exception:
                pass
        if not path or not os.path.exists(path):
            raise RuntimeError("downloaded file not found")
        return path

    try:
        return _retry(_run, attempts=3, base_delay=5.0)
    except subprocess.TimeoutExpired:
        print("  [error] download timed out")
        return None
    except Exception as e:
        print(f"  [error] yt-dlp failed: {e}")
        return None


def cleanup_dir(path):
    for p in Path(path).glob("*"):
        try:
            if p.is_file() or p.is_symlink():
                p.unlink()
            elif p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass


def find_pending_upload(out_dir):
    """Return (mp4_path, sidecar_path) if a complete mp4 + sidecar is present."""
    out_dir = Path(out_dir)
    if not out_dir.exists():
        return None
    pairs = []
    for mp4 in out_dir.glob("*.mp4"):
        sidecar = mp4.with_suffix(".json")
        if not sidecar.exists():
            continue
        if mp4.stat().st_size <= 0 or sidecar.stat().st_size <= 0:
            continue
        try:
            json.loads(sidecar.read_text(encoding="utf-8"))
        except Exception:
            continue
        pairs.append((mp4, sidecar))
    if not pairs:
        return None
    pairs.sort(key=lambda p: p[0].stat().st_mtime, reverse=True)
    return pairs[0]


def _content_type(path):
    p = str(path).lower()
    if p.endswith(".json"):
        return "application/json"
    if p.endswith(".mp4"):
        return "video/mp4"
    return "application/octet-stream"


def create_draft_release(tag, mp4_path=None, sidecar_path=None, repo=REPO):
    stem = Path(mp4_path).stem if mp4_path else tag
    cmd = [
        "gh", "release", "create", tag,
        "--draft",
        "--repo", repo,
        "--title", f"Source {stem}",
        "--notes", f"Phone-fetched source video {stem}.",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[-400:])
    return proc


# Backwards-friendly alias (creates the draft release).
_run_gh_release = create_draft_release


def _try_gh_upload(tag, file_path, attempts=3, base_delay=5.0):
    last = None
    for i in range(max(1, attempts)):
        cmd = [
            "gh", "release", "upload", tag, str(file_path),
            "--repo", REPO,
            "--clobber",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        except Exception as e:  # noqa: BLE001
            last = e
            proc = None
        if proc is not None and proc.returncode == 0:
            return True, None
        if proc is not None:
            last = RuntimeError((proc.stderr or proc.stdout or "").strip()[-400:])
        if i < attempts - 1:
            time.sleep(base_delay * (2 ** i))
    return False, last


def _get_release_id(tag):
    try:
        out = subprocess.check_output(
            ["gh", "release", "view", tag, "--repo", REPO, "--json", "databaseId"],
            text=True, stderr=subprocess.STDOUT, timeout=120,
        )
        return int(json.loads(out)["databaseId"])
    except Exception:
        pass
    try:
        out = subprocess.check_output(
            ["gh", "api", f"repos/{REPO}/releases/tags/{tag}"],
            text=True, stderr=subprocess.STDOUT, timeout=120,
        )
        return int(json.loads(out)["id"])
    except Exception:
        return None


def _curl_upload(tag, file_path):
    try:
        token = subprocess.check_output(
            ["gh", "auth", "token"], text=True, stderr=subprocess.STDOUT, timeout=120,
        ).strip()
    except Exception as e:
        return False, RuntimeError(f"could not get gh token: {e}")
    rid = _get_release_id(tag)
    if rid is None:
        return False, RuntimeError("could not resolve release id")
    name = Path(file_path).name
    url = f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets?name={urllib.parse.quote(name)}"
    cmd = [
        "curl", "--fail",
        "--retry", "5",
        "--retry-all-errors",
        "--speed-time", "60",
        "--speed-limit", "1000",
        "-H", f"Authorization: token {token}",
        "-H", f"Content-Type: {_content_type(file_path)}",
        "--data-binary", f"@{file_path}",
        "-#", url,
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=None, text=True, timeout=3600)
    except Exception as e:  # noqa: BLE001
        return False, e
    if proc.returncode != 0:
        msg = (proc.stdout or "").strip()[-400:]
        return False, RuntimeError(msg or f"curl exit {proc.returncode}")
    return True, None


def upload_asset(tag, file_path, attempts=3):
    """Upload one asset: try gh 3 times, then curl fallback."""
    ok, err = _try_gh_upload(tag, file_path, attempts=attempts)
    if ok:
        return True
    ok, err2 = _curl_upload(tag, file_path)
    if ok:
        return True
    reason = err2 if err2 is not None else (err if err is not None else "unknown error")
    print(f"  [error] upload failed: {reason}; will be retried next run.")
    return False


def publish_release(tag, repo=REPO):
    cmd = [
        "gh", "release", "edit", tag,
        "--repo", repo,
        "--draft=false",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[-400:])
    return proc


def _delete_release(tag):
    try:
        subprocess.run(
            ["gh", "release", "delete", tag, "--repo", REPO, "--yes", "--cleanup-tag"],
            capture_output=True, text=True, timeout=300,
        )
    except Exception:
        pass


def main():
    random.seed()
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    pending = find_pending_upload(WORK_DIR)
    if pending:
        mp4_path, sidecar_path = pending
        print(f"Found pending upload: {Path(mp4_path).name}")
        skip_download = True
    else:
        cleanup_dir(WORK_DIR)
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        skip_download = False
        cand = None
        mp4_path = None
        sidecar_path = None

    if not skip_download:
        print("Recap phone fetch starting.")
        cand = pick_candidate()
        if not cand:
            print("No candidate produced a usable video.")
            cleanup_dir(WORK_DIR)
            return 1

        mp4_path = download_video(cand, WORK_DIR)
        if not mp4_path:
            cleanup_dir(WORK_DIR)
            return 1
        mp4_path = Path(mp4_path)
        size = os.path.getsize(mp4_path)
        print(f"  downloaded: {mp4_path} ({size / (1024 * 1024):.1f} MB)")
        if size > MAX_BYTES:
            print(f"  file too large ({size / (1024 ** 3):.2f} GB > 1.8 GB), remove and retry later")
            try:
                os.remove(mp4_path)
            except OSError:
                pass
            cleanup_dir(WORK_DIR)
            return 1

        sidecar_path = WORK_DIR / f"{cand['id']}.json"
        sidecar = {
            "id": cand["id"],
            "url": cand["url"],
            "title": cand["title"],
            "channel": cand["channel"],
            "credit": cand["credit"],
            "license": cand["license"],
            "duration": cand["duration"],
            "description": cand["description"],
            "channel_key": cand["channel_key"],
            "channel_id": cand.get("channel_id"),
            "channel_handle": cand.get("channel_handle"),
            "language": cand.get("language"),
            "reuse": cand.get("reuse"),
            "permission_text": cand.get("permission_text"),
            "permission_check_date": cand.get("permission_check_date"),
        }
        sidecar_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        mp4_path = Path(mp4_path)
        sidecar_path = Path(sidecar_path)

    tag = "source-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    print(f"Creating draft release {tag} ...")
    try:
        create_draft_release(tag, mp4_path, sidecar_path)
    except subprocess.TimeoutExpired:
        print("  [error] release create timed out")
        return 1
    except Exception as e:
        print(f"  [error] gh release create failed: {e}")
        return 1

    print(f"  draft release created: {tag}")

    print("Uploading sidecar ...")
    if not upload_asset(tag, sidecar_path):
        _delete_release(tag)
        return 1

    print("Uploading video ...")
    if not upload_asset(tag, mp4_path):
        _delete_release(tag)
        return 1

    print("Publishing release ...")
    try:
        publish_release(tag)
    except subprocess.TimeoutExpired:
        print("  [error] publish timed out; will be retried next run.")
        _delete_release(tag)
        return 1
    except Exception as e:
        print(f"  [error] publish failed: {e}; will be retried next run.")
        _delete_release(tag)
        return 1

    print(f"  release published: {tag}")
    cleanup_dir(WORK_DIR)
    print("  cleaned up phone storage.")
    print(f"\nDone. Release tag: {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
