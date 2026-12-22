# recap-channel

YouTube → YouTube recap re-upload pipeline.

Downloads long manga/manhwa/anime recap videos from a set of allowed source
channels and re-uploads them to our own YouTube channel with a credit line,
once per day, fully on GitHub Actions (no PC).

## How it works

1. GitHub Actions cron runs daily (06:00 UTC) or via manual dispatch.
2. Pipeline lists recent uploads of each source channel, filters to long videos
   (20 min – 4 h by default), skips shorts and already-seen videos.
3. Picks one random unseen video, downloads it with yt-dlp (original file
   unchanged), uploads via YouTube Data API with the original title and
   description plus a credit line `Video by @<source>` as the last line.
4. Commits the updated seen list and upload log back to the repo.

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

## Tests

```bash
pytest
```
