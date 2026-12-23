"""Source channel definitions for the recap pipeline.

Each channel is a dict with:
  - key: short slug used on the CLI / workflow input
  - name: display name
  - handle: YouTube handle (without @) OR channel id
  - id: YouTube channel id (optional, preferred when known)
  - language: 'en' or 'hi'
  - credit: handle used in the credit line, e.g. "@Manga_Explained"

Every English source below was checked on 2026-12-22: its recap videos are
published under the Creative Commons Attribution (reuse allowed) license, so
re-uploading them with credit is allowed. The pipeline still re-checks the
license of each individual video with yt-dlp before it downloads anything, so
a channel that switches back to the standard YouTube license is skipped
automatically instead of uploading something we may not reuse.
"""

ENGLISH_CHANNELS = [
    {"key": "manhwa_recaps_midnight", "name": "Manhwa Recaps Full - Midnight", "id": "UCY_Jta3d4weoSQ-TlJjLkdw", "credit": "@ManhwaRecapsFull", "language": "en"},
    {"key": "god_tech", "name": "GOD TECH", "id": "UChKeiVPQ8Xj8f3kU7Rtvm4g", "credit": "@GODTECH", "language": "en"},
    {"key": "anime_recaps_cc", "name": "Anime  Recaps", "id": "UCJtr3dSc4HqZ7mY9nSA0CMw", "credit": "@AnimeRecaps", "language": "en"},
    {"key": "kone_recap", "name": "Kone Recap", "id": "UCxrR7Ca676vKkTQ-DD3msyw", "credit": "@KoneRecap", "language": "en"},
    {"key": "rincaps", "name": "RinCaps", "id": "UCvZUZ3_aqrSkPMm-raogUPw", "credit": "@RinCaps", "language": "en"},
    {"key": "eiji_recap", "name": "EIJI RECAP", "id": "UC2jdbLREOY7PyzioilPb4Hg", "credit": "@EIJIRECAP", "language": "en"},
    {"key": "finix_recap", "name": "Finix Recap", "id": "UCTRDPf7rCxZVNWlvMz-M_1g", "credit": "@FinixRecap", "language": "en"},
    {"key": "aniplot_recap", "name": "AniPlot Recap", "id": "UCJcyGmCxB4JAc0aN2sJQUcA", "credit": "@AniPlotRecap", "language": "en"},
    {"key": "nolimit_recap", "name": "NoLimitRecap", "id": "UCPCGZTAJL_ypbTrU4c5El1Q", "credit": "@NoLimitRecap", "language": "en"},
]

HINDI_CHANNELS = [
    {"key": "tohid_explain", "name": "TOHID EXPLAIN", "handle": "TOHIDEXPLAIN", "id": "UCAU_YnLXXQOAVljYHh-ygRA", "credit": "@TOHIDEXPLAIN", "language": "hi"},
]

# Default source set: English only.
DEFAULT_CHANNELS = [c for c in ENGLISH_CHANNELS]

ALL_CHANNELS = ENGLISH_CHANNELS + HINDI_CHANNELS


def get_channels(language="en", keys=None):
    """Return the list of source channels for the given language/keys."""
    pool = ALL_CHANNELS if language == "all" else [c for c in ALL_CHANNELS if c["language"] == language]
    if keys:
        wanted = {k.strip().lower() for k in keys}
        pool = [c for c in pool if c["key"].lower() in wanted or c.get("handle","").lower() in wanted or c.get("id","").lower() in wanted or c["name"].lower() in wanted]
    return pool


def is_approved_source(channel):
    """Return True when the channel is part of the approved source list."""
    if not channel:
        return False
    if find_channel(channel.get("key")) is not None:
        return True
    if find_channel(channel.get("name")) is not None:
        return True
    return False


def find_channel(key):
    for c in ALL_CHANNELS:
        if c["key"] == key or c.get("handle") == key or c.get("id") == key or c["name"] == key:
            return c
    # fuzzy by handle
    for c in ALL_CHANNELS:
        if c.get("handle", "").lower() == key.lower() or c["name"].lower() == key.lower():
            return c
    return None
