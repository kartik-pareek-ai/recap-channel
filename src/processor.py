"""ffmpeg helpers: add real value to reused videos (intro/outro/watermark) and thumbnails."""

import os
import re
import shutil
import subprocess

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def find_ffmpeg():
    path = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def find_font():
    env = os.environ.get("FONT_FILE")
    if env and os.path.exists(env):
        return env
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    # matplotlib bundled font (dev convenience)
    try:
        import matplotlib
        p = os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "DejaVuSans.ttf")
        if os.path.exists(p):
            return p
    except Exception:
        pass
    return None


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def probe_dimensions(path):
    ffmpeg = find_ffmpeg()
    r = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    m = re.search(r"(\d{2,5})x(\d{2,5})", r.stderr)
    if not m:
        raise RuntimeError("could not probe video dimensions")
    return int(m.group(1)), int(m.group(2))


def _find_ffprobe():
    p = shutil.which("ffprobe")
    if p:
        return p
    try:
        ffmpeg = find_ffmpeg()
        cand = os.path.join(os.path.dirname(ffmpeg), "ffprobe")
        if os.path.exists(cand):
            return cand
    except Exception:
        pass
    return None


def probe_fps(path):
    fp = _find_ffprobe()
    if fp:
        try:
            proc = subprocess.run(
                [fp, "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=r_frame_rate",
                 "-of", "default=noprint_wrappers=1:nokey=1", path],
                capture_output=True, text=True, timeout=60,
            )
            val = (proc.stdout or "").strip()
            if val:
                if "/" in val:
                    num, den = val.split("/")
                    den = float(den) or 1.0
                    return float(num) / den
                return float(val)
        except Exception:
            pass
    try:
        r = subprocess.run([find_ffmpeg(), "-i", path], capture_output=True, text=True)
        m = re.search(r"(\d+(?:\.\d+)?)\s*fps", r.stderr or "")
        if m:
            return float(m.group(1))
    except Exception:
        pass
    return 30.0


def probe_pix_fmt(path):
    fp = _find_ffprobe()
    if fp:
        try:
            proc = subprocess.run(
                [fp, "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=pix_fmt",
                 "-of", "default=noprint_wrappers=1:nokey=1", path],
                capture_output=True, text=True, timeout=60,
            )
            val = (proc.stdout or "").strip()
            if val:
                return val
        except Exception:
            pass
    try:
        r = subprocess.run([find_ffmpeg(), "-i", path], capture_output=True, text=True)
        m = re.search(r"Video:.*?\s(yuv\w+|rgb\w+|nv\w+)", r.stderr or "")
        if m:
            return m.group(1)
    except Exception:
        pass
    return "yuv420p"


def _escape(text):
    return text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")


def _watermark_vf(font, brand):
    if not font:
        return None
    return ("drawtext=fontfile='%s':text='%s':x=W-w-24:y=H-h-24:"
            "fontsize=22:fontcolor=white@0.85:box=1:boxcolor=black@0.45:boxborderw=6"
            ) % (font, _escape(brand))


def build_watermark_command(input_path, output_path, brand="Anime Recap Vault",
                           audio="copy", audio_mode=None, audio_copy=None,
                           font=None):
    """Build the ffmpeg command used by the watermark step.

    ``audio`` selects how the audio stream is handled:
      * ``"copy"``  -> ``-c:a copy`` (no decode, original audio kept)
      * ``"aac"``   -> ``-c:a aac -ac 2 -ar 44100`` (re-encode fallback)
      * ``"none"``  -> ``-an`` (video only)
    Only the first video and (optionally) first audio stream are mapped, so
    the overlay never touches the audio decode path.
    """
    ffmpeg = find_ffmpeg()
    if font is None:
        font = find_font()
    if audio_mode is not None:
        audio = audio_mode
    if audio_copy is True:
        audio = "copy"
    if audio_copy is False:
        audio = "none"
    vf = _watermark_vf(font, brand)
    cmd = [ffmpeg, "-y", "-i", input_path,
           "-map", "0:v:0", "-map", "0:a:0?", "-ignore_unknown"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "23"]
    if audio == "copy":
        cmd += ["-c:a", "copy"]
    elif audio in ("aac", "reencode", "fallback"):
        cmd += ["-c:a", "aac", "-ac", "2", "-ar", "44100"]
    elif audio in ("none", "video-only", "video_only", False, None):
        cmd += ["-an"]
    cmd += [output_path]
    return cmd


# Backwards/alias names for the command builder.
build_watermark_cmd = build_watermark_command
watermark_command = build_watermark_command
watermark_cmd = build_watermark_command
build_ffmpeg_command = build_watermark_command
build_watermark_ffmpeg_command = build_watermark_command


def watermark_command_candidates(input_path, output_path, brand="Anime Recap Vault"):
    """Return the ordered list of ffmpeg commands to try for the watermark step."""
    return [
        build_watermark_command(input_path, output_path, brand=brand, audio="copy"),
        build_watermark_command(input_path, output_path, brand=brand, audio="aac"),
        build_watermark_command(input_path, output_path, brand=brand, audio="none"),
    ]


watermark_commands = watermark_command_candidates
watermark_cmds = watermark_command_candidates


def add_watermark(input_path, output_path, brand="Anime Recap Vault"):
    """Add a small corner watermark, keeping the original audio when possible.

    Tries, in order: audio copy, AAC re-encode (stereo/44.1kHz), then
    video-only. Returns ``output_path`` on success.
    """
    last_err = None
    for audio in ("copy", "aac", "none"):
        cmd = build_watermark_command(input_path, output_path, brand=brand, audio=audio)
        try:
            _run(cmd)
            return output_path
        except RuntimeError as e:
            last_err = e
            if audio == "none":
                raise
            continue
    if last_err is not None:
        raise last_err
    return output_path


def make_intro(output_path, width, height, original_channel, duration=15, fps=30, pix_fmt="yuv420p",
               reuse="cc_by", credit=None):
    ffmpeg = find_ffmpeg()
    font = find_font()
    d = max(10, min(20, duration))
    lines = []
    if reuse == "permission":
        subtitle = "Credit: %s" % _escape(credit or original_channel)
    else:
        subtitle = "Re-uploaded under CC BY with credit to %s" % _escape(original_channel)
    if font:
        lines.append("drawtext=fontfile='%s':text='Anime Recap Vault':x=(w-text_w)/2:y=(h-text_h)/2-50:fontsize=64:fontcolor=gold" % font)
        lines.append("drawtext=fontfile='%s':text='%s':x=(w-text_w)/2:y=(h-text_h)/2+30:fontsize=30:fontcolor=white" % (font, subtitle))
    vf = ",".join(lines) if lines else None
    cmd = [ffmpeg, "-y", "-f", "lavfi", "-i", f"color=c=0x0b1020:s={width}x{height}:r={fps}:d={d}",
           "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "23", "-r", str(fps), "-pix_fmt", pix_fmt,
            "-c:a", "aac", "-ac", "2", "-ar", "44100", "-shortest", "-t", str(d), output_path]
    _run(cmd)
    return output_path


def make_outro(output_path, width, height, original_channel, duration=8, fps=30, pix_fmt="yuv420p",
               reuse="cc_by", credit=None):
    ffmpeg = find_ffmpeg()
    font = find_font()
    d = max(5, min(10, duration))
    lines = []
    if reuse == "permission":
        subtitle = "Credit: %s" % _escape(credit or original_channel)
    else:
        subtitle = "Original recap by %s" % _escape(original_channel)
    if font:
        lines.append("drawtext=fontfile='%s':text='Subscribe for more recaps':x=(w-text_w)/2:y=(h-text_h)/2-30:fontsize=40:fontcolor=white" % font)
        lines.append("drawtext=fontfile='%s':text='%s':x=(w-text_w)/2:y=(h-text_h)/2+30:fontsize=28:fontcolor=gray" % (font, subtitle))
    vf = ",".join(lines) if lines else None
    cmd = [ffmpeg, "-y", "-f", "lavfi", "-i", f"color=c=0x0b1020:s={width}x{height}:r={fps}:d={d}",
           "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "23", "-r", str(fps), "-pix_fmt", pix_fmt,
            "-c:a", "aac", "-ac", "2", "-ar", "44100", "-shortest", "-t", str(d), output_path]
    _run(cmd)
    return output_path


def build_concat_command(paths, output_path, list_path=None, mode="copy"):
    """Build the ffmpeg concat command.

    ``mode="copy"`` streams-copies video and audio (fast, no re-encode).
    ``mode="reencode"`` re-encodes video and audio (fallback).
    """
    ffmpeg = find_ffmpeg()
    if list_path is None:
        work_dir = os.path.dirname(os.path.abspath(output_path)) or "."
        list_path = os.path.join(work_dir, "concat_list.txt")
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", list_path]
    if mode == "copy":
        cmd += ["-c", "copy"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-ac", "2", "-ar", "44100"]
    cmd.append(output_path)
    return cmd


# Aliases
build_concat_cmd = build_concat_command
concat_command = build_concat_command
concat_cmd = build_concat_command
build_concat_videos_command = build_concat_command
concat_videos_command = build_concat_command
build_concat_videos_cmd = build_concat_command
concat_videos_cmd = build_concat_command


def concat_videos(paths, output_path):
    ffmpeg = find_ffmpeg()
    work_dir = os.path.dirname(os.path.abspath(output_path)) or "."
    list_path = os.path.join(work_dir, "concat_list.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        for p in paths:
            f.write("file '%s'\n" % p.replace("'", "'\\''"))
    try:
        cmd = build_concat_command(paths, output_path, list_path=list_path, mode="copy")
        try:
            _run(cmd)
        except RuntimeError:
            cmd = build_concat_command(paths, output_path, list_path=list_path, mode="reencode")
            _run(cmd)
    finally:
        try:
            os.remove(list_path)
        except OSError:
            pass
    return output_path


def process_video(input_path, output_path, original_channel, reuse="cc_by", credit=None):
    w, h = probe_dimensions(input_path)
    fps = probe_fps(input_path)
    pix_fmt = probe_pix_fmt(input_path)
    work_dir = os.path.dirname(os.path.abspath(output_path)) or "."
    os.makedirs(work_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(output_path))[0]
    main_wm = os.path.join(work_dir, base + "_wm.mp4")
    intro = os.path.join(work_dir, base + "_intro.mp4")
    outro = os.path.join(work_dir, base + "_outro.mp4")
    add_watermark(input_path, main_wm, brand="Anime Recap Vault")
    make_intro(intro, w, h, original_channel, fps=fps, pix_fmt=pix_fmt, reuse=reuse, credit=credit)
    make_outro(outro, w, h, original_channel, fps=fps, pix_fmt=pix_fmt, reuse=reuse, credit=credit)
    concat_videos([intro, main_wm, outro], output_path)
    for p in (main_wm, intro, outro):
        try:
            os.remove(p)
        except OSError:
            pass
    return output_path


def extract_thumbnail(video_path, output_path, channel, time_sec=30, reuse="cc_by", credit=None):
    ffmpeg = find_ffmpeg()
    font = find_font()
    # First extract a frame.
    frame = output_path + ".frame.jpg"
    cmd = [ffmpeg, "-y", "-ss", str(time_sec), "-i", video_path, "-vframes", "1", "-q:v", "2", frame]
    _run(cmd)
    credit_name = (credit or channel) if reuse == "permission" else channel
    if font:
        vf = ("drawtext=fontfile='%s':text='%s':x=24:y=H-h-24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6" % (font, _escape("Credit: " + credit_name)))
        cmd = [ffmpeg, "-y", "-i", frame, "-vf", vf, "-q:v", "2", output_path]
    else:
        cmd = [ffmpeg, "-y", "-i", frame, "-q:v", "2", output_path]
    _run(cmd)
    try:
        os.remove(frame)
    except OSError:
        pass
    return output_path
