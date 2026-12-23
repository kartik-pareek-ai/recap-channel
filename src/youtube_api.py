"""YouTube Data API helpers: list source videos and upload to our channel."""

import datetime
import isodate

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def build_service(credentials):
    return build("youtube", "v3", credentials=credentials)


def resolve_channel_id(service, channel):
    """Return the YouTube channel id for a source channel dict."""
    if channel.get("id"):
        return channel["id"]
    handle = channel.get("handle", "").lstrip("@")
    # Try forHandle first (modern).
    resp = service.channels().list(part="id", forHandle=handle).execute()
    items = resp.get("items", [])
    if items:
        return items[0]["id"]
    # Fallback: search by username.
    resp = service.channels().list(part="id", forUsername=handle).execute()
    items = resp.get("items", [])
    if items:
        return items[0]["id"]
    raise ValueError(f"Could not resolve channel id for handle @{handle}")


def get_uploads_playlist_id(service, channel_id):
    resp = service.channels().list(part="contentDetails", id=channel_id).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError(f"Channel not found: {channel_id}")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def _iso_duration_to_seconds(iso):
    try:
        return int(isodate.parse_duration(iso).total_seconds())
    except Exception:
        return 0


def list_channel_videos(service, channel, max_results=50):
    """Return up to max_results recent videos for a channel.

    Each item: dict with id, title, description, duration, published_at,
    channel_title, channel_id, tags, category_id.
    """
    channel_id = resolve_channel_id(service, channel)
    playlist_id = get_uploads_playlist_id(service, channel_id)

    video_ids = []
    next_page = None
    while len(video_ids) < max_results:
        resp = service.playlistItems().list(
            part="contentDetails",
            playlistId=playlist_id,
            maxResults=min(50, max_results - len(video_ids)),
            pageToken=next_page,
        ).execute()
        for it in resp.get("items", []):
            vid = it["contentDetails"].get("videoId")
            if vid:
                video_ids.append(vid)
        next_page = resp.get("nextPageToken")
        if not next_page:
            break

    if not video_ids:
        return []

    # Fetch details in batches of 50.
    out = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i + 50]
        resp = service.videos().list(
            part="snippet,contentDetails,status",
            id=",".join(batch),
        ).execute()
        for v in resp.get("items", []):
            snip = v.get("snippet", {})
            cd = v.get("contentDetails", {})
            out.append({
                "id": v["id"],
                "title": snip.get("title", ""),
                "description": snip.get("description", ""),
                "tags": snip.get("tags", []),
                "category_id": snip.get("categoryId"),
                "channel_title": snip.get("channelTitle", channel.get("name", "")),
                "channel_id": snip.get("channelId", channel_id),
                "published_at": snip.get("publishedAt"),
                "duration": _iso_duration_to_seconds(cd.get("duration", "PT0S")),
            })
    return out


def upload_video(service, file_path, title, description, tags=None, category_id=None,
                privacy="public", made_for_kids=False, language="en"):
    language = language or "en"
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": (tags or [])[:500],
            "categoryId": category_id or "24",
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": made_for_kids,
        },
    }
    media = MediaFileUpload(file_path, chunksize=10 * 1024 * 1024, resumable=True)
    req = service.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = req.next_chunk()
    return response.get("id")


def set_thumbnail(service, video_id, file_path):
    """Upload a thumbnail image for a video."""
    media = MediaFileUpload(file_path)
    req = service.thumbnails().set(videoId=video_id, media_body=media)
    return req.execute()


def post_comment(service, video_id, text):
    """Post a top-level comment on a video. Returns the comment id (or None)."""
    body = {
        "snippet": {
            "videoId": video_id,
            "topLevelComment": {
                "snippet": {
                    "textOriginal": text,
                }
            },
        }
    }
    resp = service.commentThreads().insert(part="snippet", body=body).execute()
    try:
        return resp["snippet"]["topLevelComment"]["id"]
    except Exception:
        return None
