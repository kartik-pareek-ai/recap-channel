"""Core pipeline orchestration."""

import os
import random
import shutil

from . import channels as ch_mod
from . import downloader
from . import state as state_mod
from . import youtube_api


DEFAULT_MIN_DURATION = 20 * 60       # 20 minutes
DEFAULT_MAX_DURATION = 4 * 60 * 60   # 4 hours


def build_candidates(service, channel_list, st, min_duration, max_duration):
    pool = []
    for c in channel_list:
        try:
            videos = youtube_api.list_channel_videos(service, c, max_results=50)
        except Exception as e:
            print(f"[warn] could not list videos for {c.get('name')}: {e}")
            continue
        for v in videos:
            dur = v.get("duration", 0)
            if dur < min_duration:
                continue
            if max_duration and dur > max_duration:
                continue
            if st.is_seen(v["id"]) or st.is_uploaded(v["id"]):
                continue
            v["_channel"] = c
            pool.append(v)
    return pool


def run_pipeline(config):
    """Run the pipeline. Returns a summary dict."""
    state_dir = config["state_dir"]
    seen_path = os.path.join(state_dir, "seen.json")
    uploads_path = os.path.join(state_dir, "uploads.json")
    st = state_mod.State(seen_path, uploads_path)

    service = config["service"]

    # Resolve source channels
    if config.get("source_keys"):
        channel_list = ch_mod.get_channels("all", keys=config["source_keys"])
    else:
        lang = config.get("language", "en")
        channel_list = ch_mod.get_channels(lang)
    if not channel_list:
        channel_list = ch_mod.DEFAULT_CHANNELS

    min_dur = config.get("min_duration", DEFAULT_MIN_DURATION)
    max_dur = config.get("max_duration", DEFAULT_MAX_DURATION)
    count = config.get("count", 1)
    dry_run = config.get("dry_run", False)
    out_dir = config.get("out_dir", os.path.join(state_dir, "..", "downloads"))
    out_dir = os.path.abspath(out_dir)
    cookies_file = config.get("cookies_file")
    privacy = config.get("privacy", "public")

    summary = {
        "candidates": 0,
        "picked": 0,
        "uploaded": 0,
        "dry_run": dry_run,
        "failures": [],
        "uploads": [],
    }

    pool = build_candidates(service, channel_list, st, min_dur, max_dur)
    summary["candidates"] = len(pool)
    print(f"Found {len(pool)} unseen candidate videos across {len(channel_list)} channels.")

    if not pool:
        print("No candidates available.")
        st.save()
        return summary

    random.shuffle(pool)
    picked = pool[:count]
    summary["picked"] = len(picked)

    for video in picked:
        ch = video["_channel"]
        credit = ch["credit"]
        title = video["title"]
        description = (video.get("description") or "").rstrip()
        if description:
            description = description + "\n\nVideo by " + credit
        else:
            description = "Video by " + credit

        print(f"\nProcessing: {title} ({video['id']}) from {ch['name']} ({video['duration']}s)")

        if dry_run:
            print(f"  [dry-run] would upload title: {title}")
            print(f"  [dry-run] credit line: Video by {credit}")
            summary["uploads"].append({"source_video_id": video["id"], "status": "dry-run"})
            continue

        try:
            url = downloader.video_url(video["id"])
            path = downloader.download(url, out_dir, cookies_file=cookies_file)
            print(f"  downloaded: {path}")
            uploaded_id = youtube_api.upload_video(
                service, path, title, description,
                tags=video.get("tags"), category_id=video.get("category_id"),
                privacy=privacy,
            )
            print(f"  uploaded: https://www.youtube.com/watch?v={uploaded_id}")
            entry = {
                "source_video_id": video["id"],
                "source_channel": ch["name"],
                "source_channel_key": ch["key"],
                "uploaded_video_id": uploaded_id,
                "title": title,
                "duration": video["duration"],
            }
            st.record_upload(entry)
            summary["uploads"].append(entry)
            summary["uploaded"] += 1
            # cleanup
            try:
                os.remove(path)
            except OSError:
                pass
        except Exception as e:
            msg = f"{video['id']}: {e}"
            print(f"  [error] {msg}")
            summary["failures"].append(msg)
            st.mark_seen(video["id"])
        finally:
            pass

    st.save()
    # cleanup empty downloads dir
    try:
        if os.path.isdir(out_dir) and not os.listdir(out_dir):
            os.rmdir(out_dir)
    except OSError:
        pass
    return summary
