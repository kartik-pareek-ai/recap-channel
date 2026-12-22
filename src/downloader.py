"""Download a source video with yt-dlp, keeping the original file unchanged."""

import os
import subprocess


def _cookies_args(cookies_file=None):
    args = []
    if cookies_file and os.path.exists(cookies_file):
        args += ["--cookies", cookies_file]
    return args


def download(video_url, out_dir, cookies_file=None, max_height=None):
    """Download the video and return the path to the resulting file.

    Uses yt-dlp with a single best format to avoid re-encoding. Returns the
    downloaded file path.
    """
    os.makedirs(out_dir, exist_ok=True)
    out_template = os.path.join(out_dir, "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", "best[ext=mp4]/best",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", out_template,
        "--print", "after_move:filepath",
    ]
    cmd += _cookies_args(cookies_file)
    if max_height:
        cmd += ["-S", f"res:{max_height}"]
    cmd.append(video_url)

    proc = subprocess.run(cmd, capture_output=True, text=True)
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


def video_url(video_id):
    return f"https://www.youtube.com/watch?v={video_id}"
