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
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import channels as ch_mod
from src.downloader import DEFAULT_FORMAT, is_cc_by_license

REPO = "kartik-pareek-ai/recap-channel"
MIN_DURATION = 1200
MAX_DURATION = 14400
MAX_BYTES = int(1.8 * 1024 * 1024 * 1024)
WORK_DIR = ROOT / "phone_downloads"


def gh_api_json(path):
    """Read a JSON file from the repo via the gh CLI."""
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
        raw = base64.b64decode(content)
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def load_seen_ids():
    seen = set()
    for path in ("state/seen.json", "state/uploads.json", "state/manifest.json"):
        data = gh_api_json(path)
        if data is None:
            continue
        if path.endswith("seen.json") and isinstance(data, list):
            seen.update(str(x) for x in data)
        elif path.endswith("uploads.json") and isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and entry.get("source_video_id"):
                    seen.add(str(entry["source_video_id"]))
        elif path.endswith("manifest.json") and isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and entry.get("source_video_id"):
                    seen.add(str(entry["source_video_id"]))
    # Also read local state if present.
    for local in (ROOT / "state" / "seen.json", ROOT / "state" / "uploads.json"):
        if local.exists():
            try:
                data = json.loads(local.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    for x in data:
                        if isinstance(x, dict):
                            if x.get("source_video_id"):
                                seen.add(str(x["source_video_id"]))
                        else:
                            seen.add(str(x))
            except Exception:
                pass
    return seen


def channel_url(c):
    if c.get("id"):
        return f"https://www.youtube.com/channel/{c['id']}"
    handle = str(c.get("handle", "")).lstrip("@")
    return f"https://www.youtube.com/@{handle}"


def video_url(vid):
    return f"https://www.youtube.com/watch?v={vid}"


def is_approved(c):
    try:
        return ch_mod.is_approved_source(c)
    except Exception:
        return False


def fetch_flat(url):
    import yt_dlp
    opts = {"extract_flat": True, "quiet": True, "skip_download": True, "ignoreerrors": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception as e:
            print(f"  [warn] could not list {url}: {e}")
            return []
        if not info:
            return []
        return list(info.get("entries") or [])


def fetch_meta(vid):
    import yt_dlp
    url = video_url(vid)
    opts = {"quiet": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            return ydl.extract_info(url, download=False)
        except Exception as e:
            print(f"  [warn] metadata failed for {vid}: {e}")
            return None


def collect_candidates():
    seen_ids = load_seen_ids()
    print(f"Loaded {len(seen_ids)} already-seen video ids.")
    allowed = ch_mod.get_channels("all")
    candidates = []
    for c in allowed:
        url = channel_url(c)
        print(f"Listing {c.get('name')} ...")
        entries = fetch_flat(url)
        for e in entries:
            if not isinstance(e, dict):
                continue
            vid = e.get("id")
            if not vid:
                continue
            if str(vid) in seen_ids:
                continue
            dur = e.get("duration")
            title = e.get("title") or ""
            license_value = e.get("license")
            description = e.get("description") or ""
            # Fetch full metadata if duration or license missing.
            if dur is None or license_value is None:
                full = fetch_meta(vid)
                if full:
                    dur = full.get("duration", dur)
                    license_value = full.get("license", license_value)
                    title = full.get("title", title)
                    description = full.get("description", description)
            if dur is None:
                continue
            if dur < MIN_DURATION or dur > MAX_DURATION:
                continue
            approved = is_approved(c)
            if is_cc_by_license(license_value):
                pass
            elif license_value is None and approved:
                pass
            else:
                continue
            candidates.append({
                "id": str(vid),
                "title": title,
                "duration": int(dur),
                "license": license_value,
                "description": description,
                "channel": c.get("name"),
                "credit": c.get("credit"),
                "channel_key": c.get("key"),
                "url": video_url(vid),
            })
    return candidates


def download_video(cand, out_dir):
    vid = cand["id"]
    url = cand["url"]
    template = str(out_dir / f"{vid}.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", DEFAULT_FORMAT,
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", template,
        "--print", "after_move:filepath",
        "-S", "res:1080",
        url,
    ]
    print(f"  downloading {vid} ...")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        print("  [error] download timed out")
        return None
    if proc.returncode != 0:
        print(f"  [error] yt-dlp failed: {(proc.stderr or proc.stdout).strip()[-300:]}")
        return None
    lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    path = lines[-1].strip() if lines else None
    if not path or not os.path.exists(path):
        # fallback: newest mp4 in out_dir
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
        print("  [error] downloaded file not found")
        return None
    return path


def cleanup_dir(path):
    for p in path.glob("*"):
        try:
            if p.is_file() or p.is_symlink():
                p.unlink()
            elif p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass


def main():
    random.seed()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    cleanup_dir(WORK_DIR)

    print("Recap phone fetch starting.")
    candidates = collect_candidates()
    print(f"Found {len(candidates)} unseen candidate videos.")
    if not candidates:
        print("No candidates available. Exiting.")
        return 1

    random.shuffle(candidates)
    for cand in candidates:
        print(f"\nTrying: {cand['title']} ({cand['id']}) from {cand['channel']} ({cand['duration']}s)")
        mp4_path = download_video(cand, WORK_DIR)
        if not mp4_path:
            continue
        size = os.path.getsize(mp4_path)
        print(f"  downloaded: {mp4_path} ({size / (1024*1024):.1f} MB)")
        if size > MAX_BYTES:
            print(f"  file too large ({size/(1024**3):.2f} GB > 1.8 GB), skipping and trying another")
            try:
                os.remove(mp4_path)
            except OSError:
                pass
            continue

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
        }
        sidecar_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8")

        tag = "source-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        print(f"  creating release {tag} ...")
        cmd = [
            "gh", "release", "create", tag,
            str(mp4_path), str(sidecar_path),
            "--repo", REPO,
            "--title", f"Source {cand['id']}",
            "--notes", f"Phone-fetched source video {cand['id']} ({cand['channel']}).",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        except subprocess.TimeoutExpired:
            print("  [error] release upload timed out")
            continue
        if proc.returncode != 0:
            print(f"  [error] gh release create failed: {(proc.stderr or proc.stdout).strip()[-400:]}")
            continue

        print(f"  release created: {tag}")
        # Cleanup all temp files.
        cleanup_dir(WORK_DIR)
        print("  cleaned up phone storage.")
        print(f"\nDone. Release tag: {tag}")
        return 0

    print("\nNo candidate produced a usable release.")
    cleanup_dir(WORK_DIR)
    return 1


if __name__ == "__main__":
    sys.exit(main())
