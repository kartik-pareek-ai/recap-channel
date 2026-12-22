"""Download a source video with yt-dlp, keeping the original file unchanged."""

import json
import os
import subprocess


CC_BY_LICENSE = "Creative Commons Attribution license (reuse allowed)"


def _cookies_args(cookies_file=None):
    args = []
    if cookies_file and os.path.exists(cookies_file):
        args += ["--cookies", cookies_file]
    return args


DEFAULT_DOWNLOAD_TIMEOUT = 1800
DEFAULT_METADATA_TIMEOUT = 300


def download(video_url, out_dir, cookies_file=None, max_height=None, timeout=None):
    """Download the video and return the path to the resulting file.

    Uses yt-dlp with a single best format to avoid re-encoding. Returns the
    downloaded file path.
    """
    if timeout is None:
        timeout = DEFAULT_DOWNLOAD_TIMEOUT
    os.makedirs(out_dir, exist_ok=True)
    out_template = os.path.join(out_dir, "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", "bestvideo*+bestaudio/best",
        "--remote-components", "ejs:github",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", out_template,
        "--print", "after_move:filepath",
    ]
    cmd += _cookies_args(cookies_file)
    if max_height:
        cmd += ["-S", f"res:{max_height}"]
    cmd.append(video_url)

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"yt-dlp timed out after {timeout}s")
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {proc.stderr.strip() or proc.stdout.strip()}")

    # The printed filepath is the last line.
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
    if not lines:
        raise RuntimeError("yt-dlp did not report an output file")
    path = lines[-1].strip()
    if not os.path.exists(path):
        # Fallback: find newest file in out_dir
        files = sorted(
            (os.path.join(out_dir, f) for f in os.listdir(out_dir)),
            key=os.path.getmtime, reverse=True,
        )
        if not files:
            raise RuntimeError("Downloaded file not found")
        path = files[0]
    return path


def fetch_info(video_url, cookies_file=None, timeout=None):
    """Fetch yt-dlp metadata for a video without downloading it.

    Returns the parsed info dict, including the 'license' field.
    """
    if timeout is None:
        timeout = DEFAULT_METADATA_TIMEOUT
    cmd = [
        "yt-dlp",
        "--dump-json",
        "--remote-components", "ejs:github",
        "--no-download",
        "--no-playlist",
        "--skip-download",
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
    # yt-dlp may print multiple JSON objects; take the last non-empty line.
    lines = [ln for ln in text.splitlines() if ln.strip()]
    last = lines[-1]
    try:
        return json.loads(last)
    except json.JSONDecodeError:
        # Try parsing the whole output as a single JSON object.
        return json.loads(text)


def is_cc_by_license(license_value):
    """Return True only when the license is confirmed as CC BY (reuse allowed)."""
    if not license_value or not isinstance(license_value, str):
        return False
    norm = license_value.strip().lower()
    # Accept the exact yt-dlp value and common variants.
    if "creative commons" in norm and "attribution" in norm and "reuse allowed" in norm:
        return True
    if norm in ("creative common", "creative_common", "cc-by", "cc by", "cc-by-4.0"):
        return True
    return False


def video_url(video_id):
    return f"https://www.youtube.com/watch?v={video_id}"