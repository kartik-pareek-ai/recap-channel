"""Command-line entrypoint for the recap pipeline."""

import argparse
import base64
import os
import sys
import tempfile

from google.oauth2.credentials import Credentials

from . import pipeline


SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube",
]


def build_credentials():
    client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    missing = [n for n, v in [("YOUTUBE_CLIENT_ID", client_id),
                              ("YOUTUBE_CLIENT_SECRET", client_secret),
                              ("YOUTUBE_REFRESH_TOKEN", refresh_token)] if not v]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")
    return Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )


def prepare_cookies_file():
    """Return a cookies file path if cookies are provided via env, else None."""
    path = os.environ.get("COOKIES_FILE") or os.environ.get("YOUTUBE_COOKIES")
    if path and os.path.exists(path):
        return path
    content = os.environ.get("COOKIES_CONTENT") or os.environ.get("YOUTUBE_COOKIES_CONTENT")
    if not content:
        return None
    # Support base64-encoded content.
    try:
        raw = base64.b64decode(content, validate=False)
        # Heuristic: if it decodes to text with newlines, use it.
        if b"\n" in raw:
            text = raw.decode("utf-8", errors="replace")
        else:
            text = content
    except Exception:
        text = content
    fd, tmp = tempfile.mkstemp(prefix="cookies_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    return tmp


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="YouTube->YouTube recap re-upload pipeline")
    p.add_argument("--source", help="Source channel key or handle (default: all default English channels)")
    p.add_argument("--language", default="en", choices=["en", "hi", "all"],
                   help="Language set to use (default: en)")
    p.add_argument("--count", type=int, default=1, help="Number of videos to upload (default: 1)")
    p.add_argument("--dry-run", action="store_true", help="Do not download/upload; just pick and print")
    p.add_argument("--min-duration", type=int, default=20 * 60, help="Min duration seconds (default 1200)")
    p.add_argument("--max-duration", type=int, default=4 * 60 * 60, help="Max duration seconds (default 14400)")
    p.add_argument("--download-timeout", type=int, default=1800,
                   help="Per-download timeout seconds (default 1800)")
    p.add_argument("--deadline", type=int, default=18000,
                   help="Overall pipeline deadline seconds (default 18000)")
    p.add_argument("--state-dir", default="state", help="State directory (default: state)")
    p.add_argument("--out-dir", default=None, help="Download output directory")
    p.add_argument("--source-file", default=None, help="Local source mp4 (phone handoff mode)")
    p.add_argument("--source-meta", default=None, help="Sidecar JSON for --source-file")
    p.add_argument("--privacy", default=(os.environ.get("PRIVACY_STATUS") or "public"),
                   choices=["public", "unlisted", "private"])
    p.add_argument("--force", action="store_true",
                   help="Bypass upload-day and weekly guards for this run")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    from . import youtube_api
    creds = build_credentials()
    service = youtube_api.build_service(creds)

    source_keys = [args.source] if args.source else None

    config = {
        "service": service,
        "source_keys": source_keys,
        "language": args.language if not args.source else "all",
        "count": args.count,
        "dry_run": args.dry_run,
        "min_duration": args.min_duration,
        "max_duration": args.max_duration,
        "state_dir": args.state_dir,
        "out_dir": args.out_dir or os.path.join(args.state_dir, "downloads"),
        "cookies_file": prepare_cookies_file(),
        "privacy": args.privacy or "public",
        "download_timeout": args.download_timeout,
        "deadline_seconds": args.deadline,
        "source_file": args.source_file,
        "source_meta": args.source_meta,
        "force": bool(args.force or os.environ.get("FORCE", "").strip().lower() in ("1", "true", "yes", "on")),
    }
    summary = pipeline.run_pipeline(config)
    print("\n=== SUMMARY ===")
    print(f"candidates: {summary['candidates']}")
    print(f"picked: {summary['picked']}")
    print(f"uploaded: {summary['uploaded']}")
    print(f"dry_run: {summary['dry_run']}")
    if summary["failures"]:
        print("failures:")
        for f in summary["failures"]:
            print(f"  - {f}")
    return 0 if not summary["failures"] else 1


if __name__ == "__main__":
    sys.exit(main())
