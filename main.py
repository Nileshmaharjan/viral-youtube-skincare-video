"""Browsable viral-video dashboard + refresh API."""
from dotenv import load_dotenv
load_dotenv()

import csv
import io
import os
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, or_

import scraper
from db import SessionLocal, Video, init_db

REFRESH_TOKEN = os.environ.get("REFRESH_TOKEN", "")
DEFAULT_MIN_VIEWS = int(os.environ.get("MIN_VIEWS", "30000"))
DEFAULT_DAYS = int(os.environ.get("SCRAPE_DAYS", "14"))
REGION = os.environ.get("YOUTUBE_REGION", "KR")
CRON_HOUR = os.environ.get("REFRESH_CRON_HOUR", "")  # e.g. "6" -> daily 06:00

app = FastAPI(title="Viral Skincare Video Tracker")


@app.on_event("startup")
def startup():
    init_db()
    if CRON_HOUR:
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            sched = BackgroundScheduler(timezone=os.environ.get("TZ", "Asia/Seoul"))
            sched.add_job(
                lambda: scraper.run(DEFAULT_DAYS, DEFAULT_MIN_VIEWS, REGION),
                "cron", hour=int(CRON_HOUR), minute=0, id="refresh",
            )
            sched.start()
            print(f"[sched] daily refresh at {CRON_HOUR}:00", flush=True)
        except Exception as e:  # scheduler is optional
            print(f"[sched] disabled: {e}", flush=True)


def _query(s, platform, video_format, days, min_views, q):
    qry = s.query(Video).filter(Video.views >= min_views)
    if platform and platform != "all":
        qry = qry.filter(Video.platform == platform)
    if video_format and video_format != "all":
        qry = qry.filter(Video.video_format == video_format)
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        qry = qry.filter(Video.published_at >= cutoff)
    if q:
        like = f"%{q}%"
        qry = qry.filter(or_(Video.title.ilike(like),
                             Video.channel.ilike(like),
                             Video.matched_query.ilike(like)))
    return qry


def _serialize(v):
    return {
        "id": v.id, "platform": v.platform, "url": v.url,
        "title": v.title, "channel": v.channel, "channel_url": v.channel_url,
        "thumbnail": v.thumbnail, "embed_url": v.embed_url,
        "published_at": v.published_at.isoformat() if v.published_at else None,
        "views": v.views, "likes": v.likes, "comments": v.comments,
        "duration_s": v.duration_s, "format": v.video_format,
        "matched_query": v.matched_query,
        "first_seen": v.first_seen.isoformat() if v.first_seen else None,
    }


@app.get("/api/videos")
def list_videos(
    platform: str = "all",
    format: str = "all",
    days: int = Query(0, ge=0, le=365),
    min_views: int = Query(DEFAULT_MIN_VIEWS, ge=0),
    q: str = "",
    sort: str = Query("views", pattern="^(views|published_at|likes|first_seen)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(60, ge=1, le=200),
):
    with SessionLocal() as s:
        qry = _query(s, platform, format, days, min_views, q)
        total = qry.count()
        col = {"views": Video.views, "published_at": Video.published_at,
               "likes": Video.likes, "first_seen": Video.first_seen}[sort]
        items = (qry.order_by(col.desc().nullslast())
                 .offset((page - 1) * per_page).limit(per_page).all())
    return {"total": total, "page": page, "per_page": per_page,
            "items": [_serialize(v) for v in items]}


@app.get("/api/stats")
def stats():
    with SessionLocal() as s:
        rows = (s.query(Video.platform, func.count(Video.id),
                        func.sum(Video.views))
                .group_by(Video.platform).all())
        last = s.query(func.max(Video.last_seen)).scalar()
    return {
        "by_platform": [
            {"platform": p, "videos": c, "total_views": int(v or 0)}
            for p, c, v in rows
        ],
        "total_videos": sum(c for _, c, _ in rows),
        "last_refresh": last.isoformat() if last else None,
    }


@app.get("/api/export.csv")
def export_csv(platform: str = "all", format: str = "all", days: int = 0,
               min_views: int = DEFAULT_MIN_VIEWS, q: str = ""):
    with SessionLocal() as s:
        items = (_query(s, platform, format, days, min_views, q)
                 .order_by(Video.views.desc()).all())
    buf = io.StringIO()
    buf.write("﻿")
    cols = ["platform", "views", "likes", "comments", "published_at",
            "channel", "title", "duration_s", "url"]
    w = csv.writer(buf)
    w.writerow(cols)
    for v in items:
        w.writerow([v.platform, v.views, v.likes, v.comments,
                    v.published_at.isoformat() if v.published_at else "",
                    v.channel, v.title, v.duration_s, v.url])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition":
                 'attachment; filename="viral_videos.csv"'})


@app.post("/api/refresh")
def refresh(background: BackgroundTasks, days: int = DEFAULT_DAYS,
            min_views: int = DEFAULT_MIN_VIEWS,
            x_refresh_token: str = Header("")):
    if REFRESH_TOKEN and x_refresh_token != REFRESH_TOKEN:
        raise HTTPException(401, "bad refresh token")
    background.add_task(scraper.run, days, min_views, REGION)
    return {"status": "started", "days": days, "min_views": min_views}


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse("static/index.html")


app.mount("/static", StaticFiles(directory="static"), name="static")
