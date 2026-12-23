# recap-channel

YouTube → YouTube recap re-upload pipeline.

Downloads long manga/manhwa/anime recap videos from a set of allowed source
channels and re-uploads them to our own YouTube channel with a credit line,
once per day, fully on GitHub Actions (no PC).

## How it works

1. GitHub Actions cron runs Mon/Wed/Fri/Sun (06:00 UTC) — 4 long videos per week,
   plus manual dispatch.
2. Pipeline lists recent uploads of each source channel, filters to long videos
   (20 min – 4 h by default), skips shorts and already-seen videos, and varies sources.
3. Picks unseen videos at random, verifies each is licensed CC BY (reuse allowed)
   via yt-dlp metadata at download time; skips and logs non-CC videos.
4. Downloads with yt-dlp (original file unchanged), then adds real value with ffmpeg:
   10-20 s intro, 5-10 s outro, small logo watermark in one corner, original audio kept.
5. Builds the description from the required template, keeps the original title with
   " | Anime Recap Vault", generates a thumbnail, uploads publicly, posts a pinned comment.
6. Commits the updated seen list, upload log and reuse manifest back to the repo.

## Source channels (English default)

Manga Explained, Omoshiroi Recap, Anime Recaps, KAI Manhwa Recap,
Your Manhwa Recap, Anime Meets Culture Recap Edition, Conan Recap Manhwa,
Anime Recap.

Hindi channel (TOHID EXPLAIN) is kept in the list but only used when
`--language hi` is passed; the channel is English-only for now.

## Setup

See [docs/OAUTH_SETUP.md](docs/OAUTH_SETUP.md) for OAuth scopes and refresh token.

Required GitHub secrets: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`,
`YOUTUBE_REFRESH_TOKEN`. Optional: `COOKIES_CONTENT`.

## Run locally

```bash
pip install -r requirements.txt
export YOUTUBE_CLIENT_ID=... YOUTUBE_CLIENT_SECRET=... YOUTUBE_REFRESH_TOKEN=...
python -m src.cli --dry-run
python -m src.cli --source manga_explained --count 1
```

## Description template

Built in code (`src/description.py`):

```
<hook line>

This video reuses a recap by {Channel}, shared under the Creative Commons
Attribution license (CC BY). All credit goes to them. Subscribe: {channel URL}

Original title: {title}
Creator: {creator}
Source: {source URL}
License: CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/

{hashtags}

Manga panels and artwork belong to their respective authors and publishers.
```

Never contains "fair use", "no copyright intended" or "I do not own".

## Cadence

4 long videos per week (Mon/Wed/Fri/Sun), min 20 minutes, varied sources, public.

## Tests

```bash
pytest
```

## Phone fetch

See [docs/PHONE_FETCH.md](docs/PHONE_FETCH.md).
