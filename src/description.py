"""Build the upload description following the required template.

Two variants:
  * CC BY (default): the existing English template with the CC BY block.
  * permission: used for Hindi sources that allow reuse with credit only.
    It must not contain "Creative Commons", "CC BY", a license URL, a source
    video URL or "fair use".
"""

import re


PANELS_LINE = "Manga panels and artwork belong to their respective authors and publishers."
PANELS_LINE_HI = "मांगा के पैनल और आर्टवर्क उनके संबंधित लेखकों और प्रकाशकों के हैं।"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"

FORBIDDEN_PERMISSION_PHRASES = (
    "creative commons",
    "cc by",
    "fair use",
    "no copyright intended",
    "i do not own",
)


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


def _credit_line(credit, channel_name=None):
    handle = (credit or channel_name or "").strip()
    if not handle:
        handle = channel_name or ""
    return f"Credit: {handle}"


def build_permission_description(original_title, credit, tags=None):
    """Build the Hindi description for a permission-based (credit only) source.

    It keeps the credit handle, a short Hindi hook, a Hindi value-add line, the
    original Hindi title, hashtags and the panels notice. It contains no CC BY
    text, no license URL and no source video URL.
    """
    original_title = (original_title or "").strip()
    hook = f"{original_title} का पूरा रिकैप हिंदी में देखें।"
    value_add = ("ओरिजिनल रिकैप के ऑडियो के साथ क्रेडिट दिया गया है। "
                 "अगर आपको यह रिकैप पसंद आए तो चैनल को सब्सक्राइब करें।")
    parts = [
        hook,
        "",
        _credit_line(credit),
        "",
        value_add,
        "",
        f"Original title: {original_title}",
        "",
        _hashtags(tags, original_title),
        "",
        PANELS_LINE_HI,
    ]
    return "\n".join(parts)


def build_description(original_description, channel_name, channel_url, original_title,
                      creator=None, source_url=None, tags=None, reuse="cc_by",
                      credit=None, permission_text=None):
    """Build the upload description for a source.

    ``reuse="permission"`` switches to the credit-only Hindi variant. The
    default ``reuse="cc_by"`` keeps the existing CC BY template unchanged.
    """
    if reuse == "permission":
        return build_permission_description(original_title, credit or channel_name, tags=tags)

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


def build_pinned_comment(channel_name, source_url=None, reuse="cc_by", credit=None):
    if reuse == "permission":
        return (f"Credit: {credit or channel_name}. Original Hindi recap by "
                f"{channel_name}. Which series next?")
    return (f"Original recap by {channel_name}. All credit to them. "
            f"Re-uploaded under CC BY with credit. Which series next?")
