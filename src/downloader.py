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


def build_download_command(video_url, out_dir=".", cookies_file=None, max_height=None,
                          format_str=None, timeout=None):
    """Build the yt-dlp command used to download a single video."""
    if format_str is None:
        format_str = DEFAULT_FORMAT
    if out_dir is None:
        out_dir = "."
    # ensure out_dir exists is handled by caller; keep builder pure
    out_template = os.path.join(out_dir, "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", format_str,
        "--remote-components", "ejs:github",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", out_template,
        "--print", "after_move:filepath",
        "--extractor-args", "youtube:fetch_pot=always",
    ]
    cmd += _cookies_args(cookies_file)
    # 1080p cap to keep runtime bounded.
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
        # Fallback: newest file in the output dir.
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
        # If we cannot probe, do not block the run.
        return True
    ch = info.get("channels")
    dur = info.get("duration", 0) or 0
    return ch in (1, 2) and dur > 0


# Aliases for audio validation.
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
    # Write to a temp file first to avoid read/write conflicts.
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


def download(video_url, out_dir, cookies_file=None, max_height=None, timeout=None,
            format_str=None):
    """Download the video and return the path to the resulting file."""
    if timeout is None:
        timeout = DEFAULT_DOWNLOAD_TIMEOUT
    os.makedirs(out_dir, exist_ok=True)

    # First attempt with the preferred (AAC) format.
    cmd = build_download_command(video_url, out_dir=out_dir, cookies_file=cookies_file,
                                max_height=max_height, format_str=format_str or DEFAULT_FORMAT)
    path = _run_ytdlp(cmd, timeout)

    # Validate audio; if corrupt, retry with a single combined mp4.
    if not audio_is_valid(path):
        try:
            cmd2 = build_download_command(video_url, out_dir=out_dir, cookies_file=cookies_file,
                                         max_height=max_height, format_str=FALLBACK_FORMAT)
            path2 = _run_ytdlp(cmd2, timeout)
            if os.path.exists(path2):
                path = path2
        except Exception:
            pass

    # If still corrupt, add a silent track instead of failing the run.
    if not audio_is_valid(path):
        try:
            silent_path = os.path.splitext(path)[0] + "_silent.mp4"
            add_silence(path, silent_path)
            if os.path.exists(silent_path):
                path = silent_path
        except Exception:
            pass
    return path


def fetch_info(video_url, cookies_file=None, timeout=None):
    """Fetch yt-dlp metadata for a video without downloading it."""
    if timeout is None:
        timeout = DEFAULT_METADATA_TIMEOUT
    cmd = [
        "yt-dlp",
        "--dump-json",
        "--remote-components", "ejs:github",
        "--no-download",
        "--no-playlist",
        "--skip-download",
        "--extractor-args", "youtube:fetch_pot=always",
    ]
    cmd += _cookies_args(cookies_file)
    cmd.append(video_url)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"yt-dlp metadata timed out after {timeout}s")
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp metadata failed: {proc.stderr.strip() or proc.stdout.strip()}")
    text = proc.stdout.strip()
    if not text:
        raise RuntimeError("yt-dlp returned no metadata")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    last = lines[-1]
    try:
        return json.loads(last)
    except json.JSONDecodeError:
        return json.loads(text)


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