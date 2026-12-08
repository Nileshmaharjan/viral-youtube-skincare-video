"""Free TikTok collector driven by a real browser.

TikTok's hashtag page lists video links without a login, and each video page
embeds its own stats in a __UNIVERSAL_DATA_FOR_REHYDRATION__ script tag.

This drives an ordinary Chromium with a persistent profile, the same way a
person would browse. It does not attempt to disguise itself. If TikTok
decides to show a verification wall, this reports that and stops; solve it
yourself in the window, or use the Apify source instead.

Requires:  pip install playwright && playwright install chromium
"""
import os
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HASHTAGS = ["koreanskincare", "kbeauty", "skincareroutine", "glassskin",
            "skintok", "피부관리", "스킨케어"]

PROFILE_DIR = os.environ.get(
    "TIKTOK_PROFILE_DIR", str(Path.home() / ".vvt-tiktok-profile"))
HEADLESS = os.environ.get("TIKTOK_HEADLESS", "0") not in ("0", "", "false")
DEBUG_DIR = os.environ.get("TIKTOK_DEBUG_DIR", "")

STATS_JS = """() => {
  const el = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
  if (!el) return null;
  try {
    const scope = JSON.parse(el.textContent).__DEFAULT_SCOPE__ || {};
    const item = (scope['webapp.video-detail'] || {}).itemInfo?.itemStruct;
    if (!item) return null;
    return {
      id: item.id,
      desc: item.desc || '',
      createTime: item.createTime,
      author: (item.author || {}).uniqueId || '',
      cover: (item.video || {}).cover || '',
      duration: (item.video || {}).duration || 0,
      stats: item.stats || {},
    };
  } catch (e) { return null; }
}"""

LINKS_JS = """() => [...new Set(
  [...document.querySelectorAll('a[href*="/video/"]')].map(a => a.href)
)]"""


def _log(m):
    print(m, flush=True)


def _diagnose(page, tag):
    """Say what the page actually is when the expected content is missing."""
    try:
        title = page.title() or ""
    except Exception:
        title = "<unreadable>"
    try:
        body = page.inner_text("body")[:400].replace("\n", " | ")
    except Exception:
        body = "<unreadable>"
    low = (title + " " + body).lower()

    if any(s in low for s in ("captcha", "verify to continue", "security check",
                              "too many requests", "access denied",
                              "drag the slider", "fit the puzzle",
                              "verify to co", "slide to")):
        kind = "CAPTCHA"
    elif any(s in low for s in ("log in", "sign up to", "login to continue")):
        kind = "LOGIN WALL"
    elif not body.strip():
        kind = "EMPTY PAGE (content never rendered)"
    else:
        kind = "UNEXPECTED PAGE"

    _log(f"  ! #{tag}: {kind}")
    _log(f"    title: {title[:120]}")
    _log(f"    text : {body[:220]}")

    if DEBUG_DIR:
        try:
            Path(DEBUG_DIR).mkdir(parents=True, exist_ok=True)
            shot = str(Path(DEBUG_DIR) / f"tiktok-{tag}.png")
            page.screenshot(path=shot)
            _log(f"    shot : {shot}")
        except Exception:
            pass
    return kind


def collect_tiktok_browser(days=14, min_views=30000, limit_per_tag=40,
                           hashtags=None, headless=None, delay=(1.5, 3.5)):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _log("  ! playwright not installed. Run:")
        _log("      pip install playwright && playwright install chromium")
        return []

    if headless is None:
        headless = HEADLESS
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows, seen = [], set()

    _log(f"[tiktok-browser] headless={headless} profile={PROFILE_DIR}")

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE_DIR,
            headless=headless,
            locale="en-US",
            timezone_id="Asia/Seoul",
            viewport={"width": 1366, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        for tag in (hashtags or HASHTAGS):
            _log(f"[tiktok-browser] #{tag}")
            links = []
            try:
                page.goto(f"https://www.tiktok.com/tag/{tag}",
                          wait_until="domcontentloaded", timeout=60000)
                for _ in range(12):            # poll up to ~36s
                    page.wait_for_timeout(3000)
                    links = [u for u in page.evaluate(LINKS_JS)
                             if "/video/" in u]
                    if links:
                        break
            except Exception as e:
                _log(f"  ! #{tag}: {type(e).__name__}")

            if not links:
                kind = _diagnose(page, tag)
                if kind in ("CAPTCHA", "LOGIN WALL"):
                    if headless:
                        _log("    Re-run with TIKTOK_HEADLESS=0 so you can "
                             "deal with it in the window yourself.")
                    else:
                        _log("    A window is open. Handle it there, then "
                             "re-run; the profile remembers.")
                    break
                continue

            for _ in range(3):
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(1500)
            links = [u for u in page.evaluate(LINKS_JS)
                     if "/video/" in u and u not in seen][:limit_per_tag]
            _log(f"  {len(links)} video links")

            for url in links:
                seen.add(url)
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(1200)
                    info = page.evaluate(STATS_JS)
                except Exception:
                    info = None
                if not info:
                    continue

                st = info.get("stats") or {}
                views = int(st.get("playCount") or 0)
                ts = info.get("createTime")
                when = (datetime.fromtimestamp(int(ts), timezone.utc)
                        if ts else None)
                if (when and when < cutoff) or views < min_views:
                    continue

                vid = info.get("id") or url.rsplit("/", 1)[-1]
                dur = int(info.get("duration") or 0)
                rows.append({
                    "platform": "tiktok",
                    "platform_id": f"tiktok:{vid}",
                    "url": url,
                    "embed_url": f"https://www.tiktok.com/embed/v2/{vid}",
                    "title": (info.get("desc") or "")[:500],
                    "channel": info.get("author", ""),
                    "channel_url": f"https://www.tiktok.com/@{info.get('author','')}",
                    "thumbnail": info.get("cover", ""),
                    "published_at": when,
                    "views": views,
                    "likes": int(st.get("diggCount") or 0),
                    "comments": int(st.get("commentCount") or 0),
                    "duration_s": dur,
                    "video_format": "short" if dur <= 180 else "long",
                    "matched_query": tag,
                })
                time.sleep(random.uniform(*delay))

            _log(f"  running total: {len(rows)}")

        ctx.close()

    _log(f"[tiktok-browser] {len(rows)} videos over {min_views:,} views")
    return rows
