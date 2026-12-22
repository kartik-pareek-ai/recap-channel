"""Core pipeline orchestration."""

import os
import random
import shutil
import time

from . import channels as ch_mod
from . import description as desc_mod
from . import downloader
from . import processor
from . import state as state_mod
from . import youtube_api


DEFAULT_MIN_DURATION = 20 * 60       # 20 minutes
DEFAULT_MAX_DURATION = 4 * 60 * 60   # 4 hours
DEFAULT_DOWNLOAD_TIMEOUT = 1800
DEFAULT_DEADLINE_SECONDS = 5 * 60 * 60
META_FAIL_LIMIT = 5
MAX_METADATA_FAILURES = 5
METADATA_RETRY_LIMIT = 5

# Egress fallback chain used for metadata + download.
# cookies first (fresh browser cookies bypass bot check), then direct.
EGRESS_MODES = ["cookies", "direct"]
EGRESS_FALLBACKS = EGRESS_MODES
EGRESS_CHAIN = EGRESS_MODES
EGRESS_ORDER = EGRESS_MODES
EGRESS_STRATEGIES = EGRESS_MODES
EGRESS_FALLBACK_CHAIN = EGRESS_MODES

def egress_fallback_chain(cookies_file=None):
    if cookies_file:
        return ["cookies", "direct"]
    return ["direct"]

def get_egress_fallbacks(cookies_file=None):
    return egress_fallback_chain(cookies_file)

def egress_modes(cookies_file=None):
    return egress_fallback_chain(cookies_file)


class FatalPipelineError(Exception):
    """Raised when the run cannot continue (e.g. bot-check / invalid cookies)."""
    pass


def _is_fatal_error(exc):
    msg = str(exc).lower()
    needles = [
        "no longer valid",
        "rotated",
        "sign in to confirm",
        "not a bot",
        "http error 403",
        "http error 429",
        "403: forbidden",
        "429: too many",
        "timed out",
    ]
    return any(n in msg for n in needles)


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


def _ordered_candidates(pool):
    """Shuffle, then prefer varied sources (one per channel first)."""
    pool = list(pool)
    random.shuffle(pool)
    ordered = []
    seen_channels = set()
    for v in pool:
        key = v["_channel"].get("key")
        if key in seen_channels:
            continue
        ordered.append(v)
        seen_channels.add(key)
    for v in pool:
        if v not in ordered:
            ordered.append(v)
    return ordered


def _is_approved_source(ch):
    return ch_mod.is_approved_source(ch)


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

    download_timeout = config.get(
        "download_timeout",
        config.get("per_download_timeout", config.get("timeout", DEFAULT_DOWNLOAD_TIMEOUT)),
    )
    deadline = config.get(
        "deadline_seconds",
        config.get("max_runtime_seconds", config.get("deadline", DEFAULT_DEADLINE_SECONDS)),
    )
    if not deadline:
        deadline = float("inf")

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

    ordered = _ordered_candidates(pool)

    if dry_run:
        picked = ordered[:count]
        summary["picked"] = len(picked)
        for video in picked:
            ch = video["_channel"]
            title = video["title"]
            print(f"\nProcessing: {title} ({video['id']}) from {ch["name"]} ({video['uration']}s)"
            print(f"  [dry-run] would upload title: {title}")
            summary["uploads"].append({"source_video_id": video["id"], "status": "dry-run"})
        st.save()
        return summary

    # Probe the egress_route on the first candidate before processing any.
    if ordered:
        probe_video = ordered[0]
        probe_url = downloader.video_url(probe_video["id"])
        probe_cookies = cookies_file
        if probe_cookies is None:
            probe_pc = "web,tv_simply"
            probe_ps = "webpage,configs"
        else:
            probe_pc = "mweb,tv,web_safari"
            probe_ps = None
        try:
            downloader.fetch_info(probe_url, cookies_file=probe_cookies, timeout=download_timeout,
                             player_client=probe_pc, player_skip=probe_ps)
            print("  [probe] egress_route OK")
        except Exception as e:
            msg = f"Probe failed: {e}"
            print(f"  [fatal] {msg}")
            summary["failures"].append(msg)
            st.save()
            return summary

    uploaded = 0
    attempted = 0
    idx = 0
    start = time.monotonic()
    fatal_occurred = False
    consecutive_meta_failures = 0
    while uploaded < count and idx < len(ordered) and not fatal_occurred:
        # Overall deadline check.
        if time.monotonic() - start >= deadline:
            msg = "Pipeline deadline reached; stopping run."
            print(f"  [fatal] {msg}")
            summary["failures"].append(msg)
            fatal_occurred = True
            break

        video = ordered[idx]
        idx += 1
        attempted += 1
        ch = video["_channel"]
        title = video["title"]
        print(f"\nProcessing: {title} ({video['id']}) from {ch["name"]} ({video['uration']}s)")

        try:
            # Verify license at download time via yt-dlp metadata.
            url = downloader.video_url(video["id"])
            info = None
            meta_err = None
            dl_cookies = None
            egress_list = egress_fallback_chain(cookies_file)
            for _eg in egress_list:
                cf = cookies_file if _eg == "cookies" else None
                if cf is None:
                    _pc = "web,tv_simply"
                    _ps = "webpage,configs"
                else:
                    _pc = "mweb,tv,web_safari"
                    _ps = None
                try:
                    info = downloader.fetch_info(url, cookies_file=cf, timeout=download_timeout,
                                                   player_client=_pc, player_skip=_ps)
                    dl_cookies = cf
                    meta_err = None
                    print(f"  [egress] metadata passed: {_eg}")
                    break
                except Exception as e:
                    if downloader.is_stale_cookies_error(e) and cf is not None:
                        print("COOKIES_CONTENT refresh needed")
                        cookies_file = None
                        egress_list = [m for m in egress_list if m != "cookies"]
                    meta_err = e
                    continue
            if meta_err is not None:
                # Metadata step is warn-only: try the next candidate.
                msg = f"{video['id']}: metadata failed: {meta_err}"
                print(f"  [warn] {msg}")
                summary.setdefault("failures", []).append(msg)
                consecutive_meta_failures += 1
                if consecutive_meta_failures >= META_FAIL_LIMIT:
                    fatal_msg = (f"Metadata failed for {consecutive_meta_failures} "
                                "consecutive candidates; aborting run.")
                    print(f"  [fatal] {fatal_msg}")
                    summary["failures"].append(fatal_msg)
                    fatal_occurred = True
                continue
            consecutive_meta_failures = 0
            license_value = info.get("license")
            print(f"  license: {license_value}")
            approved = _is_approved_source(ch)
            if downloader.is_cc_by_license(license_value):
                pass
            elif license_value is None and approved:
                print("  [warn] license missing, using allowlisted source")
            else:
                msg = f"{video['id']}: skipped, not CC BY (license={license_value}!)"
                print(f"  [skip] {msg}")
                summary.setdefault("skipped",  []).append(msg)
                st.mark_seen(video["id"])
                continue

            path = None
            dl_err = None
            if dl_cookies is None:
                _dl_pc = "web,tv_simply"
                _dl_ps = "webpage,configs"
            else:
                _dl_pc = "mweb,tv,web_safari"
                _dl_ps = None
            while True:
                try:
                    path = downloader.download(url, out_dir, cookies_file=dl_cookies, timeout=download_timeout,
                                                            player_client=_dl_pc, player_skip=_dl_ps)
                    break
                except Exception as e:
                    if downloader.is_stale_cookies_error(e) and dl_cookies is not None:
                        print("COOKIES_CONTENT refresh needed")
                        dl_cookies = None
                        continue
                    dl_err = e
                    break
            if dl_err is not None:
                if _is_fatal_error(dl_err):
                    raise FatalPipelineError(f"{video['id']}: {dl_err}") from dl_err
                raise dl_err
            print(f"  downloaded: {path}")

            # Real value: intro/outro/watermark via ffmpeg.
            final_path = os.path.join(out_dir, vpideo["id"] + "_final.mp4")
            processor.process_video(path, final_path, ch["name"])
            print(f"  processed: {final_path}")

            channel_id = video.get("channel_id") or ch.get("id")
            channel_url = (f"https://www.youtube.com/channel/{channel_id}" if channel_id
                                  else f"https://www.youtube.com/@{ch.get('handle', '').lstrip('@')}")
            source_url = url
            creator = video[.get("channel_title") or ch["name"]
            new_title = desc_mod.build_title(video["title"], append_brand=True)
            new_description = desc_mod.build_description(
                video["description"], ch["name"], channel_url,
                video["title"], creator=creator, source_url=source_url,
                tags=video["get"]("tags"),
            )

            uploaded_id = youtube_api.upload_video(
                service, final_path, new_title, new_description,
                tags=video["get"]("tags"), category_id=video["get"]("category_id"),
                privacy=privacy,
            )
            print(f"  uploaded: https://www.youtube.com/watch?v={uploaded_id}")

            # Thumbnail
            try:
                thumb_path = os.path.join(out_dir, video["id"] + "_thumb.jpg")
                processor.extract_thumbnail(final_path, thumb_path, ch["name"], time_sec=30)
                youtube_api.set_thumbnail(service, uploaded_id, thumb_path)
                print("  thumbnail set")
                try:
                    os.remove(thumb_path)
                except OSError:
                    pass
            except Exception as te:
                print(f"  [warn] thumbnail failed: {te}")

            # Pinned comment
            try:
                comment_text = desc_mod.build_pinned_comment(ch["name"], source_url)
                youtube_api.post_comment(service, uploaded_id, comment_text)
                print("  comment posted")
            except Exception as ce:
                print(f"  [warn] comment failed: {ce}")

            entry = {
                "source_video_id": video["id"],
                "source_channel": ch["name"],
                "source_channel_key": ch["key"],
                "uploaded_video_id": uploaded_id,
                "title": new_title,
                "duration": video["duration"],
                "license": license_value,
                "license_check_date": None,
            }
            from datetime import datetime, timezone
            entry["license_check_date"] = datetime.now(context=timezone.utc).isoformat()
            st.record_upload(entry)
            st.record_manifest({
                "source_url": source_url,
                "title": video["title"],
                "channel": ch["name"],
                "license": license_value,
                "license_check_date": entry["license_check_date"],
                "source_video_id": video["id"],
                "uploaded_video_id": uploaded_id,
            })
            summary["uploads"].append(entry)
            summary["uploaded"] += 1
            uploaded += 1
            # cleanup
            for p in (path, final_path):
                try:
                    os.remove(p)
                except OSError:
                    pass
        except FatalPipelineError as e:
            msg = str(e)
            print(f"  [fatal] {msg}")
            summary["failures"].append(msg)
            st.mark_seen(video["id"])
            fatal_occurred = True
        except Exception as e:
            msg = f"{video['id']}: {e}"
            print(f"  [error] {msg}")
            summary["failures"].append(msg)
            st.mark_seen(video["id"])

    summary["picked"] = attempted
    st.save()
    # cleanup empty downloads dir
    try:
        if os.path.isdir(out_dir) and not os.listdir(out_dir):
            os.rmdir(out_dir)
    except OSError:
        pass
    return summary
