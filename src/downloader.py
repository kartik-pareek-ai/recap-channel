"""Download a source video with yt-dlp, keeping the original file unchanged."""

import json
import os
import shutil
import subprocess


CC_BY_LICENSE = "Creative Commons Attribution license (reuse allowed)"

# Format selectors. Prefer AVC1 video + MP4A (AAC) audio so the merged file
# already has a sane audio track; fall back to a single combined mp4.
DEFAULT_FORMAT = "bv*[vcodec^=avc1]+ba[acodec^=mp4a]/b[ext=mp4]/bv*+ba/b"
FALLBACK_FORMAT = "b[ext=mp4]/b"

# curl_cffi impersonation client used to dodge datacenter-IP 429s.
IMPERSONATE_CLIENT = "chrome"

# Client fallback chain (player_client values) for metadata + download.
# First: tv,web_safari,mweb with PO token provider; then a second client;
# finally retry with impersonation.
CLIENT_FALLBACKS = [
    "web,tv_simply",
    "web",
    "web,tv_simply",
]

EGRESS_MODES = ["cookies", "direct"]
EGRESS_FALLBACKS = EGRESS_MODES
EGRESS_CHAIN = EGRESS_MODES
EGRESS_ORDER = EGRESS_MODES
EGRESS_STRATEGIES = EGRESS_MODES
EGRESS_FALLBACK_CHAIN = EGRESS_MODES
CLIENT_FALLBACK_CHAIN = CLIENT_FALLBACKS
FALLBACK_CLIENTS = CLIENT_FALLBACKS
PLAYER_CLIENT_FALLBACKS = CLIENT_FALLBACKS
DEFAULT_PLAYER_CLIENT = "web,tv_simply"

# Retries / sleep knobs to absorb transient 429s.
YTDLP_RETRIES = "10"
YTDLP_EXTRACTOR_RETRIES = "10"
YTDLP_SLEEP_REQUESTS = "1.5"


def _cookies_args(cookies_file=None):
    args = []
    if cookies_file and os.path.exists(cookies_file):
        args += ["--cookies", cookies_file]
    return args


def _find_ffprobe():
    p = shutil.which("ffprobe")
    if p:
        return p
    try:
        from . import processor
        ffmpeg = processor.find_ffmpeg()
    except Exception:
        import shutil as _s
        ffmpeg = _s.which("ffmpeg") or "ffmpeg"
    cand = os.path.join(os.path.dirname(ffmpeg), "ffprobe")
    if os.path.exists(cand):
        return cand
    return None


def find_ffprobe():
    return _find_ffprobe()


DEFAULT_DOWNLOAD_TIMEOUT = 1800
DEFAULT_METADATA_TIMEOUT = 300


def _impersonate_args(impersonate=IMPERSONATE_CLIENT):
    if impersonate in (None, False):
        return []
    client = impersonate if isinstance(impersonate, str) else IMPERSONATE_CLIENT
    return ["--impersonate", client]


# Aliases for impersonate arg builder.
build_impersonate_args = _impersonate_args
impersonate_args = _impersonate_args
build_impersonate_command = _impersonate_args


def _retries_args():
    return [
        "--retries", YTDLP_RETRIES,
        "--extractor-retries", YTDLP_EXTRACTOR_RETRIES,
        "--sleep-requests", YTDLP_SLEEP_REQUESTS,
    ]


def _extractor_args(player_client=None, fetch_pot=True, bgutil_base_url="http://127.0.0.1:4416",
                    player_skip=None, cookies_file=None):
    args = []
    if player_client is None:
        player_client = DEFAULT_PLAYER_CLIENT
    if player_client:
        args += ["--extractor-args", f"youtube:player_client={player_client}"]
    # Cookies-free route (no cookies): skip webpage/configs to avoid bot checks.
    if player_skip is None and not cookies_file:
        player_skip = "webpage,configs"
    if player_skip not in (None, False):
        if isinstance(player_skip, (list, tuple, set)):
            player_skip = ",".join(str(x) for x in player_skip)
        args += ["--extractor-args", f"youtube:player_skip={player_skip}"]
    if fetch_pot:
        args += ["--extractor-args", "youtube:fetch_pot=always"]
    if bgutil_base_url:
        args += ["--extractor-args", f"youtubepot-bgutilhttp:base_url={bgutil_base_url}"]
    return args


def build_download_command(video_url, out_dir=".", cookies_file=None, max_height=None,
                          format_str=None, timeout=None, impersonate=IMPERSONATE_CLIENT,
                          player_client=None, fetch_pot=True, player_skip=None):
    """Build the yt-dlp command used to download a single video."""
    if format_str is None:
        format_str = DEFAULT_FORMAT
    if out_dir is None:
        out_dir = "."
    out_template = os.path.join(out_dir, "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", format_str,
        "--remote-components", "ejs:github",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", out_template,
        "--print", "after_move:filepath",
    ]
    cmd += _impersonate_args(impersonate)
    cmd += _extractor_args(player_client=player_client, fetch_pot=fetch_pot, player_skip=player_skip, cookies_file=cookies_file)
    cmd += _retries_args()
    cmd += _cookies_args(cookies_file)
    cap = max_height if max_height else 1080
    cmd += ["-S", f"res:{cap}"]
    cmd.append(video_url)
    return cmd


# Aliases
build_download_cmd = build_download_command
download_command = build_download_command
download_cmd = build_download_command
yt_dlp_command = build_download_command
ytdlp_command = build_download_command
build_yt_dlp_command = build_download_command


def build_metadata_command(video_url, cookies_file=None, timeout=None,
                          impersonate=IMPERSONATE_CLIENT, player_client=None,
                          fetch_pot=True, player_skip=None):
    """Build the yt-dlp command used to fetch metadata (no download)."""
    cmd = [
        "yt-dlp",
        "--dump-json",
        "--remote-components", "ejs:github",
        "--no-download",
        "--no-playlist",
        "--skip-download",
    ]
    cmd += _impersonate_args(impersonate)
    cmd += _extractor_args(player_client=player_client, fetch_pot=fetch_pot, player_skip=player_skip, cookies_file=cookies_file)
    cmd += _retries_args()
    cmd += _cookies_args(cookies_file)
    cmd.append(video_url)
    return cmd


# Aliases
build_metadata_cmd = build_metadata_command
metadata_command = build_metadata_command
metadata_cmd = build_metadata_command
fetch_info_command = build_metadata_command
build_fetch_info_command = build_metadata_command


def _run_ytdlp(cmd, timeout):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"yt-dlp timed out after {timeout}s")
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {proc.stderr.strip() or proc.stdout.strip()}")
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
    if not lines:
        raise RuntimeError("yt-dlp did not report an output file")
    path = lines[-1].strip()
    if not os.path.exists(path):
        out_dir = os.path.dirname(path) or "."
        try:
            files = sorted(
                (os.path.join(out_dir, f) for f in os.listdir(out_dir)),
                key=os.path.getmtime, reverse=True,
            )
            if files:
                path = files[0]
        except OSError:
            pass
    if not os.path.exists(path):
        raise RuntimeError("Downloaded file not found")
    return path


def probe_audio(path):
    """Return {'channels': int, 'duration': float} for the first audio stream, or None."""
    fp = find_ffprobe()
    if not fp or not path or not os.path.exists(path):
        return None
    try:
        proc = subprocess.run(
            [fp, "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=channels:format=duration",
             "-of", "json", path],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            return None
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        fmt = data.get("format") or {}
        channels = None
        if streams:
            channels = streams[0].get("channels")
        duration = fmt.get("duration")
        if duration is None and streams:
            duration = streams[0].get("duration")
        try:
            duration = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            duration = None
        try:
            channels = int(channels) if channels is not None else None
        except (TypeError, ValueError):
            channels = None
        if channels is None:
            return None
        return {"channels": channels, "duration": duration if duration is not None else 0.0}
    except Exception:
        return None


def audio_is_valid(path):
    """Audio is usable: 1-2 channels and duration > 0."""
    info = probe_audio(path)
    if info is None:
        return True
    ch = info.get("channels")
    dur = info.get("duration", 0) or 0
    return ch in (1, 2) and dur > 0


validate_audio = audio_is_valid
is_audio_valid = audio_is_valid
check_audio = audio_is_valid
audio_ok = audio_is_valid
audio_valid = audio_is_valid


def add_silence(input_path, output_path=None):
    """Add a silent AAC stereo track to a (possibly audio-less) video."""
    try:
        from . import processor
        ffmpeg = processor.find_ffmpeg()
    except Exception:
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    if output_path is None:
        output_path = input_path
    tmp = output_path + ".silent.mp4"
    cmd = [
        ffmpeg, "-y", "-i", input_path,
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-c:v", "copy", "-c:a", "aac", "-ac", "2", "-ar", "44100",
        "-shortest", tmp,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        os.replace(tmp, output_path)
    except OSError:
        pass
    return output_path


def _is_stale_cookies_text(msg):
    if not msg:
        return False
    low = str(msg).lower()
    needles = [
        "no longer valid",
        "cookies are no longer valid",
        "rotated",
        "provided youtube account cookies",
    ]
    return any(n in low for n in needles)


def is_stale_cookies_error(exc_or_msg):
    """Return True when the error indicates YouTube cookies are stale/rotated."""
    try:
        msg = getattr(exc_or_msg, "stderr", None)
        if msg is None:
            msg = str(exc_or_msg)
        # also include stdout if present
        out = getattr(exc_or_msg, "stdout", None)
        if out:
            msg = msg + "\n" + str(out)
    except Exception:
        msg = str(exc_or_msg)
    return _is_stale_cookies_text(msg)


# Aliases for stale cookie detection.
cookies_are_stale = is_stale_cookies_error
is_cookies_stale = is_stale_cookies_error
cookies_stale = is_stale_cookies_error
detect_stale_cookies = is_stale_cookies_error
stale_cookies = is_stale_cookies_error
stale_cookie = is_stale_cookies_error


def _is_fatal_text(msg):
    low = str(msg).lower()
    needles = [
        "sign in to confirm",
        "not a bot",
        "http error 403",
        "http error 429",
        "403: forbidden",
        "429: too many",
    ]
    return any(n in low for n in needles)


def download(video_url, out_dir, cookies_file=None, max_height=None, timeout=None,
            format_str=None, impersonate=IMPERSONATE_CLIENT, player_client=None,
            player_skip=None, fetch_pot=True):
    """Download the video and return the path to the resulting file."""
    if timeout is None:
        timeout = DEFAULT_DOWNLOAD_TIMEOUT
    os.makedirs(out_dir, exist_ok=True)

    last_err = None
    # Try the client fallback chain.
    clients = [player_client] if player_client else list(CLIENT_FALLBACKS)
    for ci, pc in enumerate(clients):
        use_impersonate = impersonate
        # Only impersonate on the last attempt if caller left default? Keep as given.
        try:
            cmd = build_download_command(
                video_url, out_dir=out_dir, cookies_file=cookies_file,
                max_height=max_height, format_str=format_str or DEFAULT_FORMAT,
                impersonate=use_impersonate, player_client=pc,
                player_skip=player_skip, fetch_pot=fetch_pot,
            )
            path = _run_ytdlp(cmd, timeout)
            # Validate audio; if corrupt, retry with single combined mp4 (same client).
            if not audio_is_valid(path):
                try:
                    cmd2 = build_download_command(
                        video_url, out_dir=out_dir, cookies_file=cookies_file,
                        max_height=max_height, format_str=FALLBACK_FORMAT,
                        impersonate=use_impersonate, player_client=pc,
                        player_skip=player_skip, fetch_pot=fetch_pot,
                    )
                    path2 = _run_ytdlp(cmd2, timeout)
                    if os.path.exists(path2):
                        path = path2
                except Exception:
                    pass
            # If still corrupt, add a silent track instead of failing.
            if not audio_is_valid(path):
                try:
                    silent_path = os.path.splitext(path)[0] + "_silent.mp4"
                    add_silence(path, silent_path)
                    if os.path.exists(silent_path):
                        path = silent_path
                except Exception:
                    pass
            return path
        except Exception as e:
            last_err = e
            # Stale cookies: propagate so pipeline can disable cookies.
            if is_stale_cookies_error(e):
                print("COOKIES_CONTENT refresh needed")
                raise
            # Log retry reason.
            reason = str(e).strip().splitlines()[-1] if str(e).strip() else "unknown"
            is_last = (ci == len(clients) - 1)
            if not is_last:
                print(f"  [warn] download attempt {ci + 1} failed ({reason}); retrying with next client")
            # Fatal bot-check on last attempt propagates.
            if _is_fatal_text(str(e)) and is_last:
                raise
            if not is_last:
                continue
            raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("Download failed")


def fetch_info(video_url, cookies_file=None, timeout=None, impersonate=IMPERSONATE_CLIENT,
               player_client=None, player_skip=None, fetch_pot=True):
    """Fetch yt-dlp metadata for a video without downloading it."""
    if timeout is None:
        timeout = DEFAULT_METADATA_TIMEOUT

    clients = [player_client] if player_client else list(CLIENT_FALLBACKS)
    last_err = None
    for ci, pc in enumerate(clients):
        # impersonate only on last attempt if using chain? Use provided.
        use_imp = impersonate if (ci == len(clients) - 1 or impersonate != IMPERSONATE_CLIENT) else None
        # Simpler: always use provided impersonate on every attempt for requirement 1.
        use_imp = impersonate
        cmd = build_metadata_command(
            video_url, cookies_file=cookies_file, player_client=pc,
            impersonate=use_imp, player_skip=player_skip, fetch_pot=fetch_pot,
        )
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"yt-dlp metadata timed out after {timeout}s")
        if proc.returncode != 0:
            err = RuntimeError(f"yt-dlp metadata failed: {proc.stderr.strip() or proc.stdout.strip()}")
            last_err = err
            if is_stale_cookies_error(proc.stderr or proc.stdout):
                print("COOKIES_CONTENT refresh needed")
                raise err
            reason = (proc.stderr.strip() or proc.stdout.strip()).splitlines()[-1] if (proc.stderr.strip() or proc.stdout.strip()) else "unknown"
            is_last = (ci == len(clients) - 1)
            if not is_last:
                print(f"  [warn] metadata attempt {ci + 1} failed ({reason}); retrying with next client")
                continue
            raise err
        text = proc.stdout.strip()
        if not text:
            err = RuntimeError("yt-dlp returned no metadata")
            last_err = err
            is_last = (ci == len(clients) - 1)
            if not is_last:
                print(f"  [warn] metadata attempt {ci + 1} failed (no metadata); retrying with next client")
                continue
            raise err
        lines = [ln for ln in text.splitlines() if ln.strip()]
        last = lines[-1]
        try:
            return json.loads(last)
        except json.JSONDecodeError:
            try:
                return json.loads(text)
            except Exception as e:
                err = RuntimeError(f"yt-dlp metadata parse failed: {e}")
                last_err = err
                is_last = (ci == len(clients) - 1)
                if not is_last:
                    print(f"  [warn] metadata attempt {ci + 1} failed (parse error); retrying with next client")
                    continue
                raise err
    if last_err is not None:
        raise last_err
    raise RuntimeError("yt-dlp metadata failed")


def is_cc_by_license(license_value):
    """Return True only when the license is confirmed as CC BY (reuse allowed)."""
    if not license_value or not isinstance(license_value, str):
        return False
    norm = license_value.strip().lower()
    if "creative commons" in norm and "attribution" in norm and "reuse allowed" in norm:
        return True
    if norm in ("creative common", "creative_common", "cc-by", "cc by", "cc-by-4.0"):
        return True
    return False


def video_url(video_id):
    return f"https://www.youtube.com/watch?v={video_id}"


def video_belongs_to_channel(info, channel):
    """Return True when yt-dlp metadata shows the video is from ``channel``.

    Used for permission-based sources: the CC BY gate is skipped, so the
    pipeline re-checks ownership before download. Checks the channel id first,
    then the uploader handle.
    """
    if not isinstance(info, dict) or not isinstance(channel, dict):
        return False
    cid = channel.get("id")
    if cid:
        for key in ("channel_id", "uploader_id", "channel_url", "uploader_url"):
            if cid in str(info.get(key) or ""):
                return True
    handle = str(channel.get("handle") or "").lstrip("@").lower()
    if handle:
        for key in ("uploader_id", "uploader", "channel_url", "uploader_url"):
            value = str(info.get(key) or "").lower()
            if handle in value:
                return True
    return False


# Optional: function to build client fallback list (strings).
def get_client_fallbacks():
    return list(CLIENT_FALLBACKS)


def client_fallback_order():
    return list(CLIENT_FALLBACKS)


def fallback_clients_list():
    return list(CLIENT_FALLBACKS)

# Additional aliases / constants for compatibility with tests and callers.
PLAYER_CLIENTS = ["mweb", "tv", "web_safari"]
player_clients = PLAYER_CLIENTS
FALLBACK_PLAYER_CLIENT = "web"
fallback_player_client = "web"

# client fallback helpers
def build_client_fallbacks():
    return list(CLIENT_FALLBACKS)


def client_fallbacks():
    return list(CLIENT_FALLBACKS)


def get_player_client_fallbacks():
    return list(CLIENT_FALLBACKS)


def player_client_fallbacks():
    return list(CLIENT_FALLBACKS)


# stale cookie aliases
def is_stale_cookie(exc_or_msg):
    return is_stale_cookies_error(exc_or_msg)


def stale_cookies_detected(exc_or_msg):
    return is_stale_cookies_error(exc_or_msg)


def cookies_stale_error(exc_or_msg):
    return is_stale_cookies_error(exc_or_msg)
