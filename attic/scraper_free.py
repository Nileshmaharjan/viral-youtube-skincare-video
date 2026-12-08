"""Zero-cost collectors. No paid API account needed.

TikTok hashtag pages via yt-dlp. Best effort: TikTok changes its pages
often, so treat an empty result as "try Apify instead", not as a bug.
"""
from datetime import datetime, timedelta, timezone

HASHTAGS = ["koreanskincare", "kbeauty", "skincareroutine", "glassskin",
            "skintok", "피부관리", "스킨케어"]


def _log(m):
    print(m, flush=True)


def collect_tiktok_free(days=14, limit=60, hashtags=None):
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        _log("  ! yt-dlp not installed (pip install yt-dlp), skipping")
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    opts = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "extract_flat": False, "playlistend": limit,
        "ignoreerrors": True, "socket_timeout": 30,
    }
    rows = []
    broken = 0
    for tag in (hashtags or HASHTAGS):
        url = f"https://www.tiktok.com/tag/{tag}"
        _log(f"[tiktok-free] {tag}")
        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:
            _log(f"  ! {tag}: {e}")
            continue
        if not (info or {}).get("entries"):
            broken += 1
        for e in (info or {}).get("entries") or []:
            if not e:
                continue
            ts = e.get("timestamp")
            when = (datetime.fromtimestamp(ts, timezone.utc) if ts else None)
            if when and when < cutoff:
                continue
            vid = e.get("id")
            if not vid:
                continue
            rows.append({
                "platform": "tiktok",
                "platform_id": f"tiktok:{vid}",
                "url": e.get("webpage_url") or "",
                "embed_url": f"https://www.tiktok.com/embed/v2/{vid}",
                "title": (e.get("title") or e.get("description") or "")[:500],
                "channel": e.get("uploader") or e.get("uploader_id") or "",
                "channel_url": e.get("uploader_url") or "",
                "thumbnail": e.get("thumbnail") or "",
                "published_at": when,
                "views": int(e.get("view_count") or 0),
                "likes": int(e.get("like_count") or 0),
                "comments": int(e.get("comment_count") or 0),
                "duration_s": int(e.get("duration") or 0),
                "video_format": "short",
                "matched_query": tag,
            })
    if not rows and broken:
        _log("[tiktok-free] FAILED: TikTok returned nothing for every hashtag. "
             "yt-dlp's TikTok extractor is blocked (\"No working app info is "
             "available\"). This is not a config problem and there is no free "
             "fix. Set APIFY_TOKEN and use --platforms tiktok instead.")
    else:
        _log(f"[tiktok-free] {len(rows)} items")
    return rows
