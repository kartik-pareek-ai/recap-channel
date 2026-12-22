"""Source channel definitions for the recap pipeline.

Each channel is a dict with:
  - key: short slug used on the CLI / workflow input
  - name: display name
  - handle: YouTube handle (without @) OR channel id
  - id: YouTube channel id (optional, preferred when known)
  - language: 'en' or 'hi'
  - credit: handle used in the credit line, e.g. "@Manga_Explained"
"""

ENGLISH_CHANNELS = [
    {"key": "manga_explained", "name": "Manga Explained", "handle": "Manga_Explained", "credit": "@Manga_Explained", "language": "en"},
    {"key": "omoshiroi_recap", "name": "Omoshiroi Recap", "handle": "omoshiroirecap", "credit": "@omoshiroirecap", "language": "en"},
    {"key": "anime_recaps", "name": "Anime Recaps", "handle": "animerecapschannel", "credit": "@animerecapschannel", "language": "en"},
    {"key": "kai_manhwa_recap", "name": "KAI Manhwa Recap", "handle": "KAIMhanhaRecap-r5o", "credit": "@KAIMhanhaRecap-r5o", "language": "en"},
    {"key": "your_manhwa_recap", "name": "Your Manhwa Recap", "handle": "YourManhwaRecap-p4g", "credit": "@YourManhwaRecap-p4g", "language": "en"},
    {"key": "anime_meets_culture", "name": "Anime Meets Culture Recap Edition", "handle": "AnimeMeetsCultureRecapEdition", "credit": "@AnimeMeetsCultureRecapEdition", "language": "en"},
    {"key": "anime_recap", "name": "Anime Recap", "id": "UCoAgvm2dAHyOLL_ng4IwpOA", "credit": "@AnimeRecap", "language": "en"},
    {"key": "conan_recap_manhwa", "name": "Conan Recap Manhwa", "handle": "Conanrecapmanhwa", "credit": "@Conanrecapmanhwa", "language": "en"},
]

HINDI_CHANNELS = [
    {"key": "tohid_explain", "name": "TOHID EXPLAIN", "handle": "TOHIDEXPLAIN", "credit": "@TOHIDEXPLAIN", "language": "hi"},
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
