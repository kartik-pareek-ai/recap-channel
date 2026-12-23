"""Core pipeline orchestration."""

import datetime
import json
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


def _force(config):
    """Return True when the run should bypass day/weekly guards."""
    if not isinstance(config, dict):
        return False
    value = config.get("force", None)
    if value is None:
        value = config.get("force_upload", config.get("bypass_guards", config.get("bypass_guard", False)))
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _iso_week(value=None):
    """Return (iso_year, iso_week) for a datetime or ISO timestamp string."""
    if value is None:
        value = datetime.datetime.now(datetime.timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime.datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    iso = value.isocalendar()
    return (iso.year, iso.week)


def is_weekly_upload_allowed(state, now=None):
    """Return True when no upload has been recorded in the current ISO week."""
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    current = _iso_week(now)
    if current is None:
        return True
    for entry in (getattr(state, "uploads", None) or []):
        ts = entry.get("uploaded_at") or entry.get("license_check_date")
        if ts and _iso_week(ts) == current:
            return False
    return True


# Aliases for the weekly guard.
weekly_upload_allowed = is_weekly_upload_allowed
weekly_guard_allowed = is_weekly_upload_allowed
is_weekly_allowed = is_weekly_upload_allowed
check_weekly_limit = is_weekly_upload_allowed
weekly_limit_ok = is_weekly_upload_allowed


def _ist_now(now=None):
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo("Asia/Kolkata"))
    except Exception:
        return now.astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))


def is_upload_day_allowed(now=None, weekday=None):
    """Return True when today (Asia/Kolkata) is the configured upload weekday.

    Weekday numbers use Sunday = 0 (so Sunday is 0, Monday is 1, ... Saturday is 6).
    Configurable via the UPLOAD_WEEKDAY env var (default 0 = Sunday).
    """
    if weekday is None:
        weekday = os.environ.get("UPLOAD_WEEKDAY", "0")
    try:
        weekday = int(weekday)
    except (TypeError, ValueError):
        weekday = 0
    ist = _ist_now(now)
    today = (ist.weekday() + 1) % 7
    return today == weekday


# Aliases for the upload-day guard.
upload_day_allowed = is_upload_day_allowed
is_upload_day = is_upload_day_allowed
check_upload_day = is_upload_day_allowed
upload_day_ok = is_upload_day_allowed


def _retry(callable_fn, attempts=3, base_delay=2.0):
    """Call callable_fn with retries and exponential back-off on exceptions."""
    last = None
    for i in range(max(1, attempts)):
        try:
            return callable_fn()
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                try:
                    time.sleep(base_delay * (2 ** i))
                except Exception:
                    pass
    if last is not None:
        raise last
    return None


def sidecar_belongs_to_channel(meta, channel):
    """Return True when a phone sidecar belongs to the given source channel."""
    if not isinstance(meta, dict) or not isinstance(channel, dict):
        return False
    cid = channel.get("id")
    mcid = meta.get("channel_id")
    if cid and mcid:
        return cid == mcid
    name = (channel.get("name") or "").strip().lower()
    mname = (meta.get("channel") or "").strip().lower()
    if name and name == mname:
        return True
    handle = str(channel.get("handle") or "").lstrip("@").lower()
    mhandle = str(meta.get("channel_handle") or "").lstrip("@").lower()
    return bool(handle) and handle == mhandle


def evaluate_license_gate(license_value, channel, info=None):
    """Return (allowed, reason) for a source video.

    * permission channels: skip the CC BY check, but require that the video
      metadata still belongs to that channel.
    * cc_by channels: unchanged strict/allowlisted CC BY behaviour.
    """
    reuse = ch_mod.reuse_type(channel)
    if reuse == "permission":
        if info is not None and not downloader.video_belongs_to_channel(info, channel):
            return False, "video does not belong to permission source channel"
        return True, "permission source (credit required)"
    approved = _is_approved_source(channel)
    try:
        if downloader.is_cc_by_license(license_value):
            return True, "cc_by"
    except Exception:
        pass
    if license_value is None and approved:
        return True, "allowlisted source, license missing"
    return False, f"not CC BY (license={license_value!r})"


def check_sidecar_license(meta, channel=None):
    """Return True when a phone sidecar's license passes the reuse gate."""
    if not isinstance(meta, dict):
        return False
    license_value = meta.get("license")
    approved = False
    if channel is None:
        try:
            channel = ch_mod.find_channel(meta.get("channel"))
        except Exception:
            channel = None
    if ch_mod.has_reuse_permission(channel):
        return sidecar_belongs_to_channel(meta, channel)
    if channel is not None:
        try:
            approved = ch_mod.is_approved_source(channel)
        except Exception:
            approved = False
    try:
        if downloader.is_cc_by_license(license_value):
            return True
    except Exception:
        pass
    if license_value is None and approved:
        return True
    return False


# Aliases for the sidecar license check.
sidecar_license_ok = check_sidecar_license
validate_sidecar_license = check_sidecar_license
is_sidecar_license_ok = check_sidecar_license
sidecar_license_valid = check_sidecar_license
check_sidecar_license_ok = check_sidecar_license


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
    # Local-file mode: source already downloaded on the phone.
    if config.get("source_file") or config.get("source_path") or config.get("source_mp4"):
        return run_local_pipeline(config)
    state_dir = config["state_dir"]
    seen_path = os.path.join(state_dir, "seen.json")
    uploads_path = os.path.join(state_dir, "uploads.json")
    st = state_mod.State(seen_path, uploads_path)

    # Weekly guard: keep exactly one upload per ISO week.
    if not config.get("dry_run", False) and not _force(config) and not is_weekly_upload_allowed(st):
        msg = "Weekly upload limit: an upload already exists for this ISO week; refusing (dry_run allowed)."
        print(f"  [refuse] {msg}")
        st.save()
        return {
            "candidates": 0,
            "picked": 0,
            "uploaded": 0,
            "dry_run": False,
            "failures": [msg],
            "uploads": [],
        }

    # Upload-day guard (Sunday IST by default).
    if not config.get("dry_run", False) and not _force(config) and not is_upload_day_allowed(
            None, config.get("upload_weekday", os.environ.get("UPLOAD_WEEKDAY", "0"))):
        msg = "waiting for Sunday: uploads are only allowed on the configured weekday (Asia/Kolkata)."
        print(f"  [refuse] {msg}")
        st.save()
        return {
            "candidates": 0,
            "picked": 0,
            "uploaded": 0,
            "dry_run": False,
            "failures": [msg],
            "uploads": [],
        }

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
            print(f"\nProcessing: {title} ({video['id']}) from {ch['name']} ({video['duration']}s)")
            print(f"  [dry-run] would upload title: {title}")
            summary["uploads"].append({"source_video_id": video["id"], "status": "dry-run"})
        st.save()
        return summary

    # Probe the egress route on the first candidate before processing any.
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
            print("  [probe] egress route OK")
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
        print(f"\nProcessing: {title} ({video['id']}) from {ch['name']} ({video['duration']}s)")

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
            reuse = ch_mod.reuse_type(ch)
            print(f"  license: {license_value} reuse: {reuse}")
            allowed, reason = evaluate_license_gate(license_value, ch, info=info)
            if not allowed:
                msg = f"{video['id']}: skipped, {reason}"
                print(f"  [skip] {msg}")
                summary.setdefault("skipped", []).append(msg)
                st.mark_seen(video["id"])
                continue
            if reuse == "permission":
                print(f"  [permission] reuse allowed with credit to {ch.get('credit')}")
            elif downloader.is_cc_by_license(license_value):
                pass
            elif license_value is None and _is_approved_source(ch):
                print("  [warn] license missing, using allowlisted source")

            path = None
            dl_err = None
            dl_attempts = 0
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
                    dl_attempts += 1
                    if dl_attempts < 2 and not _is_fatal_error(e):
                        print(f"  [warn] download failed ({e}); retrying once")
                        continue
                    dl_err = e
                    break
            if dl_err is not None:
                if _is_fatal_error(dl_err):
                    raise FatalPipelineError(f"{video['id']}: {dl_err}") from dl_err
                raise dl_err
            print(f"  downloaded: {path}")

            # Real value: intro/outro/watermark via ffmpeg.
            final_path = os.path.join(out_dir, video["id"] + "_final.mp4")
            credit = ch.get("credit") or ch["name"]
            processor.process_video(path, final_path, ch["name"], reuse=reuse, credit=credit)
            print(f"  processed: {final_path}")

            channel_id = video.get("channel_id") or ch.get("id")
            channel_url = (f"https://www.youtube.com/channel/{channel_id}" if channel_id
                          else f"https://www.youtube.com/@{ch.get('handle','').lstrip('@')}")
            source_url = url
            creator = video.get("channel_title") or ch["name"]
            new_title = desc_mod.build_title(video["title"], append_brand=True)
            new_description = desc_mod.build_description(
                video.get("description", ""), ch["name"], channel_url,
                video["title"], creator=creator, source_url=source_url,
                tags=video.get("tags"), reuse=reuse, credit=credit,
                permission_text=ch.get("permission_text"),
            )

            uploaded_id = youtube_api.upload_video(
                service, final_path, new_title, new_description,
                tags=video.get("tags"), category_id=video.get("category_id"),
                privacy=privacy, language=ch.get("language", "en"),
            )
            print(f"  uploaded: https://www.youtube.com/watch?v={uploaded_id}")

            # Thumbnail
            try:
                thumb_path = os.path.join(out_dir, video["id"] + "_thumb.jpg")
                processor.extract_thumbnail(final_path, thumb_path, ch["name"], time_sec=30,
                                            reuse=reuse, credit=credit)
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
                comment_text = desc_mod.build_pinned_comment(ch["name"], source_url,
                                                             reuse=reuse, credit=credit)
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
                "reuse": reuse,
                "license_check_date": None,
            }
            from datetime import datetime, timezone
            entry["license_check_date"] = datetime.now(timezone.utc).isoformat()
            manifest = {
                "source_url": source_url,
                "title": video["title"],
                "channel": ch["name"],
                "license": license_value,
                "reuse": reuse,
                "license_check_date": entry["license_check_date"],
                "source_video_id": video["id"],
                "uploaded_video_id": uploaded_id,
            }
            if reuse == "permission":
                manifest.update({
                    "source_title": video["title"],
                    "channel_handle": ch.get("handle"),
                    "permission_text": ch.get("permission_text"),
                    "permission_check_date": ch.get("permission_check_date"),
                })
            st.record_upload(entry)
            st.record_manifest(manifest)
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


def run_local_pipeline(config):
    """Run the pipeline from a locally downloaded source file (phone handoff)."""
    state_dir = config["state_dir"]
    seen_path = os.path.join(state_dir, "seen.json")
    uploads_path = os.path.join(state_dir, "uploads.json")
    st = state_mod.State(seen_path, uploads_path)

    source_file = config.get("source_file") or config.get("source_path") or config.get("source_mp4")
    source_meta = config.get("source_meta") or config.get("source_metadata") or config.get("meta_file")

    summary = {
        "candidates": 1,
        "picked": 0,
        "uploaded": 0,
        "dry_run": config.get("dry_run", False),
        "failures": [],
        "uploads": [],
    }
    dry_run = config.get("dry_run", False)

    # Weekly guard.
    if not dry_run and not _force(config) and not is_weekly_upload_allowed(st):
        msg = "Weekly upload limit: an upload already exists for this ISO week; refusing (dry_run allowed)."
        print(f"  [refuse] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    # Upload-day guard (Sunday IST by default).
    if not dry_run and not _force(config) and not is_upload_day_allowed(
            None, config.get("upload_weekday", os.environ.get("UPLOAD_WEEKDAY", "0"))):
        msg = "waiting for Sunday: uploads are only allowed on the configured weekday (Asia/Kolkata)."
        print(f"  [refuse] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    # Load sidecar metadata.
    if not source_meta or not os.path.exists(source_meta):
        msg = f"Source metadata file not found: {source_meta}"
        print(f"  [error] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary
    try:
        with open(source_meta, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        msg = f"Could not read source metadata: {e}"
        print(f"  [error] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    video_id = meta.get("id")
    if not video_id:
        msg = "Source metadata missing 'id'."
        print(f"  [error] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    # Server-side pre-upload guard: refuse duplicates already uploaded.
    if st.is_uploaded(video_id):
        msg = f"{video_id}: refused, source id already uploaded in uploads.json"
        print(f"  [refuse] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary
    # Skip anything already present in state.
    if st.is_seen(video_id):
        msg = f"{video_id}: skipped, video id already in seen state"
        print(f"  [skip] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    # Resolve channel from approved list.
    channel = None
    try:
        channel = ch_mod.find_channel(meta.get("channel"))
    except Exception:
        channel = None
    if channel is None:
        channel = {
            "key": meta.get("channel"),
            "name": meta.get("channel"),
            "credit": meta.get("credit"),
            "language": "en",
        }

    # Sidecar license check (existing CC BY gate).
    if not check_sidecar_license(meta, channel):
        msg = f"{video_id}: skipped, sidecar license not CC BY (license={meta.get('license')!r})"
        print(f"  [skip] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    if not source_file or not os.path.exists(source_file):
        msg = f"Source file not found: {source_file}"
        print(f"  [error] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    min_dur = config.get("min_duration", DEFAULT_MIN_DURATION)
    max_dur = config.get("max_duration", DEFAULT_MAX_DURATION)
    duration = meta.get("duration", 0) or 0
    if duration and (duration < min_dur or (max_dur and duration > max_dur)):
        msg = f"{video_id}: duration {duration}s outside allowed range"
        print(f"  [skip] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    title = meta.get("title") or ""
    description = meta.get("description") or ""
    tags = meta.get("tags") or []
    category_id = meta.get("category_id")
    channel_name = channel.get("name") or meta.get("channel") or ""
    credit = meta.get("credit") or channel.get("credit") or channel_name
    channel_id = channel.get("id") or meta.get("channel_id")
    channel_url = (f"https://www.youtube.com/channel/{channel_id}" if channel_id
                   else f"https://www.youtube.com/@{str(channel.get('handle','')).lstrip('@')}")
    source_url = meta.get("url") or downloader.video_url(video_id)
    creator = meta.get("creator") or meta.get("channel") or channel_name

    # Skip if the source link or caption (title) is already in state.
    if any(isinstance(m, dict) and m.get("source_url") == source_url
           for m in getattr(st, "manifest", [])):
        msg = f"{video_id}: skipped, source link already in state"
        print(f"  [skip] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary
    if any(isinstance(m, dict) and m.get("title") == title and title
           for m in getattr(st, "manifest", [])):
        msg = f"{video_id}: skipped, source caption already in state"
        print(f"  [skip] {msg}")
        summary["failures"].append(msg)
        st.save()
        return summary

    print(f"\\nProcessing (local): {title} ({video_id}) from {channel_name} ({duration}s)")

    if dry_run:
        print(f"  [dry-run] would upload title: {title}")
        summary["picked"] = 1
        summary["uploads"].append({"source_video_id": video_id, "status": "dry-run"})
        st.save()
        return summary

    service = config.get("service")
    out_dir = config.get("out_dir") or os.path.join(state_dir, "downloads")
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    privacy = config.get("privacy", "public")
    final_path = os.path.join(out_dir, video_id + "_final.mp4")

    reuse = ch_mod.reuse_type(channel)
    credit_name = credit or channel_name
    try:
        processor.process_video(source_file, final_path, channel_name, reuse=reuse, credit=credit_name)
        print(f"  processed: {final_path}")

        new_title = desc_mod.build_title(title, append_brand=True)
        new_description = desc_mod.build_description(
            description, channel_name, channel_url,
            title, creator=creator, source_url=source_url, tags=tags,
            reuse=reuse, credit=credit_name, permission_text=channel.get("permission_text"),
        )

        uploaded_id = _retry(lambda: youtube_api.upload_video(
            service, final_path, new_title, new_description,
            tags=tags, category_id=category_id, privacy=privacy,
            language=channel.get("language", "en"),
        ), attempts=3)
        print(f"  uploaded: https://www.youtube.com/watch?v={uploaded_id}")

        # Thumbnail
        try:
            thumb_path = os.path.join(out_dir, video_id + "_thumb.jpg")
            processor.extract_thumbnail(final_path, thumb_path, channel_name, time_sec=30,
                                        reuse=reuse, credit=credit_name)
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
            comment_text = desc_mod.build_pinned_comment(channel_name, source_url,
                                                         reuse=reuse, credit=credit_name)
            youtube_api.post_comment(service, uploaded_id, comment_text)
            print("  comment posted")
        except Exception as ce:
            print(f"  [warn] comment failed: {ce}")

        from datetime import datetime, timezone
        entry = {
            "source_video_id": video_id,
            "source_channel": channel_name,
            "source_channel_key": channel.get("key"),
            "uploaded_video_id": uploaded_id,
            "title": new_title,
            "duration": duration,
            "license": meta.get("license"),
            "reuse": reuse,
            "license_check_date": datetime.now(timezone.utc).isoformat(),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "source": "phone",
        }
        manifest = {
            "source_url": source_url,
            "title": title,
            "channel": channel_name,
            "license": meta.get("license"),
            "reuse": reuse,
            "license_check_date": entry["license_check_date"],
            "source_video_id": video_id,
            "uploaded_video_id": uploaded_id,
        }
        if reuse == "permission":
            manifest.update({
                "source_title": title,
                "channel_handle": channel.get("handle") or meta.get("channel_handle"),
                "permission_text": channel.get("permission_text") or meta.get("permission_text"),
                "permission_check_date": channel.get("permission_check_date") or meta.get("permission_check_date"),
            })
        st.record_upload(entry)
        st.record_manifest(manifest)
        summary["uploads"].append(entry)
        summary["uploaded"] += 1
        summary["picked"] = 1
        # cleanup
        for p in (source_file, final_path):
            try:
                if p and os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
    except Exception as e:
        msg = f"{video_id}: {e}"
        print(f"  [error] {msg}")
        summary["failures"].append(msg)
        st.mark_seen(video_id)
    finally:
        try:
            if os.path.isdir(out_dir) and not os.listdir(out_dir):
                os.rmdir(out_dir)
        except OSError:
            pass

    st.save()
    return summary


# Aliases for local-file mode.
run_pipeline_local = run_local_pipeline
run_local = run_local_pipeline
run_local_mode = run_local_pipeline
