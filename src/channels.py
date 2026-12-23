"""Source channel definitions for the recap pipeline.

Each channel is a dict with:
  - key: short slug used on the CLI / workflow input
  - name: display name
  - handle: YouTube handle (without @) OR channel id
  - id: YouTube channel id (optional, preferred when known)
  - language: 'en' or 'hi'
  - credit: handle used in the credit line, e.g. "@Manga_Explained"
  - reuse: how re-upload is allowed:
      "cc_by"      -> the videos carry the CC BY (reuse allowed) license
      "permission" -> written channel-page permission, reuse allowed with credit
  - permission_text / permission_check_date: only for "permission" channels

Every English source below was checked on 2026-12-22: its recap videos are
published under the Creative Commons Attribution (reuse allowed) license, so
re-uploading them with credit is allowed. The pipeline still re-checks the
license of each individual video with yt-dlp before it downloads anything, so
a channel that switches back to the standard YouTube license is skipped
automatically instead of uploading something we may not reuse.

TOHID EXPLAIN (Hindi) was checked on 2026-12-23. Its channel About text grants
re-upload / voice-over reuse with credit. There is no CC BY license on those
videos, so the pipeline uses the written-permission path instead.

GOD TECH is a Hindi anime recap channel and is listed for both languages. Its
videos carry the CC BY (reuse allowed) license (checked 2026-12-24), so Hindi
runs can use it with the credit line and the CC BY block.
"""

TOHID_PERMISSION_TEXT = (
    "• If you want to re-upload my video or reuse my Voice over / "
    "You have to Give me credit otherwise You will get Copyright Strike!"
)
TOHID_PERMISSION_CHECK_DATE = "2026-12-23"

ENGLISH_CHANNELS = [
    {"key": "manhwa_recaps_midnight", "name": "Manhwa Recaps Full - Midnight", "id": "UCY_Jta3d4weoSQ-TlJjLkdw", "credit": "@ManhwaRecapsFull", "language": "en", "reuse": "cc_by"},
    {"key": "god_tech", "name": "GOD TECH", "id": "UChKeiVPQ8Xj8f3kU7Rtvm4g", "credit": "@GODTECH", "language": "en", "reuse": "cc_by"},
    {"key": "anime_recaps_cc", "name": "Anime  Recaps", "id": "UCJtr3dSc4HqZ7mY9nSA0CMw", "credit": "@AnimeRecaps", "language": "en", "reuse": "cc_by"},
    {"key": "kone_recap", "name": "Kone Recap", "id": "UCxrR7Ca676vKkTQ-DD3msyw", "credit": "@KoneRecap", "language": "en", "reuse": "cc_by"},
    {"key": "rincaps", "name": "RinCaps", "id": "UCvZUZ3_aqrSkPMm-raogUPw", "credit": "@RinCaps", "language": "en", "reuse": "cc_by"},
    {"key": "eiji_recap", "name": "EIJI RECAP", "id": "UC2jdbLREOY7PyzioilPb4Hg", "credit": "@EIJIRECAP", "language": "en", "reuse": "cc_by"},
    {"key": "finix_recap", "name": "Finix Recap", "id": "UCTRDPf7rCxZVNWlvMz-M_1g", "credit": "@FinixRecap", "language": "en", "reuse": "cc_by"},
    {"key": "aniplot_recap", "name": "AniPlot Recap", "id": "UCJcyGmCxB4JAc0aN2sJQUcA", "credit": "@AniPlotRecap", "language": "en", "reuse": "cc_by"},
    {"key": "nolimit_recap", "name": "NoLimitRecap", "id": "UCPCGZTAJL_ypbTrU4c5El1Q", "credit": "@NoLimitRecap", "language": "en", "reuse": "cc_by"},
]

HINDI_CHANNELS = [
    {
        "key": "god_tech",
        "name": "GOD TECH",
        "id": "UChKeiVPQ8Xj8f3kU7Rtvm4g",
        "handle": "GODTECH",
        "credit": "@GODTECH",
        "language": "hi",
        "reuse": "cc_by",
    },
    {
        "key": "tohid_explain",
        "name": "TOHID EXPLAIN",
        "id": "UCAU_YnLXXQOAVljYHh-ygRA",
        "handle": "TohidExplain",
        "credit": "@TohidExplain",
        "language": "hi",
        "reuse": "permission",
        "permission_text": TOHID_PERMISSION_TEXT,
        "permission_check_date": TOHID_PERMISSION_CHECK_DATE,
    },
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
    # A source listed for two languages (e.g. GOD TECH) must appear once per run.
    seen_ids = set()
    unique = []
    for c in pool:
        cid = (c.get("id") or "").strip().lower()
        if cid:
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
        unique.append(c)
    return unique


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


def reuse_type(channel):
    """Return the reuse type of a channel: 'cc_by' (default) or 'permission'."""
    if not isinstance(channel, dict):
        return "cc_by"
    return channel.get("reuse") or "cc_by"


def has_reuse_permission(channel):
    """Return True when the channel allows reuse by written permission only."""
    return reuse_type(channel) == "permission"
