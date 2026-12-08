"""Insert a few demo rows so the UI can be checked without API keys."""
from datetime import datetime, timedelta, timezone
from db import init_db, upsert_videos

now = datetime.now(timezone.utc)
demo = [
    dict(platform="youtube", platform_id="youtube:demo1",
         url="https://www.youtube.com/watch?v=demo1",
         embed_url="https://www.youtube.com/embed/demo1",
         title="7-step Korean glass skin routine that actually works",
         channel="K-Beauty Lab", channel_url="", thumbnail="",
         published_at=now - timedelta(days=2), views=412_000, likes=31_000,
         comments=870, duration_s=58, video_format="short",
         matched_query="glass skin"),
    dict(platform="tiktok", platform_id="tiktok:demo2",
         url="https://www.tiktok.com/@demo/video/2",
         embed_url="", title="dermatologist reacts to skin barrier myths",
         channel="drskin", channel_url="", thumbnail="",
         published_at=now - timedelta(days=5), views=1_200_000, likes=180_000,
         comments=4_200, duration_s=42, video_format="short",
         matched_query="skintok"),
    dict(platform="instagram", platform_id="instagram:demo3",
         url="https://www.instagram.com/p/demo3/", embed_url="",
         title="모공관리 before and after, 4 weeks", channel="seoul.derma",
         channel_url="", thumbnail="",
         published_at=now - timedelta(days=9), views=96_000, likes=7_400,
         comments=310, duration_s=31, video_format="short",
         matched_query="피부관리"),
    dict(platform="youtube", platform_id="youtube:demo4",
         url="https://www.youtube.com/watch?v=demo4", embed_url="",
         title="low view video that should be filtered out",
         channel="tiny channel", channel_url="", thumbnail="",
         published_at=now - timedelta(days=1), views=1_200, likes=12,
         comments=1, duration_s=600, video_format="long", matched_query="test"),
]
init_db()
print(upsert_videos(demo))
