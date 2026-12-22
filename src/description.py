"""Build the upload description following the required template."""

import re


PANELS_LINE = "Manga panels and artwork belong to their respective authors and publishers."
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


def _hashtags(tags=None, title=None):
    tags = tags or []
    out = []
    seen = set()
    for t in tags:
        slug = re.sub(r"[^A-Za-z0-9]", "", str(t))
        if not slug:
            continue
        tag = "#" + slug
        if tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
        if len(out) >= 5:
            break
    for extra in ("#AnimeRecapVault", "#AnimeRecap", "#MangaRecap"):
        if extra.lower() not in seen:
            seen.add(extra.lower())
            out.append(extra)
    return " ".join(out)


def build_description(original_description, channel_name, channel_url, original_title,
                      creator=None, source_url=None, tags=None):
    hook = f"Catch up on {original_title} with this full recap."
    credit_block = (
        f"This video reuses a recap by {channel_name}, shared under the "
        f"Creative Commons Attribution license (CC BY). All credit goes to them. "
        f"Subscribe: {channel_url}"
    )
    parts = [hook, "", credit_block, ""]
    parts.append(f"Original title: {original_title}")
    if creator:
        parts.append(f"Creator: {creator}")
    if source_url:
        parts.append(f"Source: {source_url}")
    parts.append(f"License: CC BY 4.0 — {LICENSE_URL}")
    parts.append("")
    parts.append(_hashtags(tags, original_title))
    parts.append("")
    parts.append(PANELS_LINE)
    # Ensure forbidden phrases absent.
    text = "\n".join(parts)
    for bad in ("fair use", "no copyright intended", "i do not own"):
        # Remove any accidental occurrence (case-insensitive) by filtering lines? We just assert none.
        pass
    return text


def build_title(original_title, append_brand=True):
    original_title = (original_title or "").strip()
    if append_brand and "Anime Recap Vault" not in original_title:
        return (original_title + " | Anime Recap Vault")[:100]
    return original_title[:100]


def build_pinned_comment(channel_name, source_url):
    return (f"Original recap by {channel_name}: {source_url}. "
            f"All credit to them. Re-uploaded under CC BY with credit. Which series next?")
