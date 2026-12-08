"""Collect recent high-view skincare / K-beauty videos from YouTube.

Uses the official YouTube Data API v3. Free quota is 10,000 units/day;
a search costs 100 units and a stats lookup costs 1, so one full pass over
the keyword list below costs about 1,800 units.
"""
from dotenv import load_dotenv
load_dotenv()

import os
import re
import time
from datetime import datetime, timedelta, timezone

import requests

from db import upsert_videos

YT_SEARCH = "https://www.googleapis.com/youtube/v3/search"
YT_VIDEOS = "https://www.googleapis.com/youtube/v3/videos"

KEYWORDS = [
    "korean skincare routine", "k-beauty", "glass skin", "skin barrier",
    "acne treatment", "retinol routine", "sunscreen review",
    "aesthetic clinic treatment", "skin booster", "laser facial",
    "피부관리", "스킨케어 루틴", "물광피부", "모공관리", "여드름 치료",
    "리프팅 시술", "피부과 추천", "쿠션 추천",
]


def _log(m):
    print(m, flush=True)


def _dur_to_seconds(dur):
    m = re.fullmatch(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur or "")
    if not m:
        return 0
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _parse_ts(ts):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _chunked(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _search(api_key, query, published_after, region, pages):
    ids, token = [], None
    for _ in range(max(1, pages)):
        params = {
            "key": api_key, "part": "id", "q": query, "type": "video",
            "order": "viewCount", "publishedAfter": published_after,
            "maxResults": 50, "regionCode": region,
        }
        if token:
            params["pageToken"] = token
        try:
            r = requests.get(YT_SEARCH, params=params, timeout=30)
        except requests.RequestException as e:
            _log(f"  ! search network error: {e}")
            break
        if r.status_code != 200:
            _log(f"  ! search {r.status_code}: {r.text[:200]}")
            break
        data = r.json()
        ids += [i["id"]["videoId"] for i in data.get("items", [])
                if i.get("id", {}).get("videoId")]
        token = data.get("nextPageToken")
        if not token:
            break
    return ids


def _hydrate(api_key, id_to_query):
    rows = []
    for batch in _chunked(list(id_to_query), 50):
        try:
            r = requests.get(YT_VIDEOS, params={
                "key": api_key, "part": "snippet,statistics,contentDetails",
                "id": ",".join(batch), "maxResults": 50,
            }, timeout=30)
        except requests.RequestException as e:
            _log(f"  ! stats network error: {e}")
            continue
        if r.status_code != 200:
            _log(f"  ! stats {r.status_code}: {r.text[:200]}")
            continue
        for it in r.json().get("items", []):
            vid = it["id"]
            sn = it.get("snippet", {})
            st = it.get("statistics", {})
            secs = _dur_to_seconds(it.get("contentDetails", {}).get("duration"))
            th = sn.get("thumbnails", {})
            thumb = (th.get("high") or th.get("medium")
                     or th.get("default") or {}).get("url", "")
            rows.append({
                "platform": "youtube",
                "platform_id": f"youtube:{vid}",
                "url": f"https://www.youtube.com/watch?v={vid}",
                "embed_url": f"https://www.youtube.com/embed/{vid}",
                "title": sn.get("title", ""),
                "channel": sn.get("channelTitle", ""),
                "channel_url":
                    f"https://www.youtube.com/channel/{sn.get('channelId','')}",
                "thumbnail": thumb,
                "published_at": _parse_ts(sn.get("publishedAt")),
                "views": int(st.get("viewCount") or 0),
                "likes": int(st.get("likeCount") or 0),
                "comments": int(st.get("commentCount") or 0),
                "duration_s": secs,
                "video_format": "short" if secs and secs <= 180 else "long",
                "matched_query": id_to_query.get(vid, ""),
            })
    return rows


def run(days=14, min_views=30000, region=None, pages=1, keywords=None):
    api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key:
        _log("  ! YOUTUBE_API_KEY not set")
        return {"scraped": 0, "kept": 0, "new": 0, "refreshed": 0}

    region = region or os.environ.get("YOUTUBE_REGION", "KR")
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")

    id_to_query = {}
    for kw in (keywords or KEYWORDS):
        _log(f"[youtube] {kw}")
        for vid in _search(api_key, kw, after, region, pages):
            id_to_query.setdefault(vid, kw)
        time.sleep(0.2)
    _log(f"[youtube] {len(id_to_query)} candidates")

    rows = _hydrate(api_key, id_to_query)
    kept = [r for r in rows if r["views"] >= min_views and r["url"]]
    added, updated = upsert_videos(kept)
    _log(f"[done] scraped={len(rows)} kept={len(kept)} "
         f"new={added} refreshed={updated}")
    return {"scraped": len(rows), "kept": len(kept),
            "new": added, "refreshed": updated}


if __name__ == "__main__":
    import argparse
    from db import init_db

    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--min-views", type=int, default=30000)
    p.add_argument("--region", default=None, help="YouTube regionCode, e.g. KR")
    p.add_argument("--pages", type=int, default=1,
                   help="result pages per keyword (100 quota units each)")
    a = p.parse_args()

    init_db()
    run(a.days, a.min_views, a.region, a.pages)
