"""Storage layer. SQLite by default, Postgres via DATABASE_URL."""
from dotenv import load_dotenv
load_dotenv()

import os

from sqlalchemy import (BigInteger, Column, DateTime, Integer, String, Text,
                        create_engine, func)
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./data/viral.db")

# Hosted Postgres providers hand out "postgres://..." or "postgresql://...".
# SQLAlchemy 2 rejects the first outright, so normalise both to psycopg2.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://",
                                        "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://",
                                        "postgresql+psycopg2://", 1)

if DATABASE_URL.startswith("sqlite"):
    os.makedirs("data", exist_ok=True)
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


class Video(Base):
    __tablename__ = "viral_videos"

    id = Column(Integer, primary_key=True)
    platform = Column(String(16), index=True, nullable=False)
    platform_id = Column(String(128), unique=True, index=True, nullable=False)
    url = Column(Text, nullable=False)
    title = Column(Text, default="")
    channel = Column(String(256), default="")
    channel_url = Column(Text, default="")
    thumbnail = Column(Text, default="")
    embed_url = Column(Text, default="")
    published_at = Column(DateTime(timezone=True), index=True)
    views = Column(BigInteger, default=0, index=True)
    likes = Column(BigInteger, default=0)
    comments = Column(BigInteger, default=0)
    duration_s = Column(Integer, default=0)
    video_format = Column(String(8), default="short")  # short | long
    matched_query = Column(String(256), default="")
    first_seen = Column(DateTime(timezone=True), server_default=func.now())
    last_seen = Column(DateTime(timezone=True), server_default=func.now(),
                       onupdate=func.now())


def init_db():
    Base.metadata.create_all(engine)


def upsert_videos(rows):
    """Insert new videos, refresh stats on ones already stored."""
    added = updated = 0
    with SessionLocal() as s:
        for r in rows:
            existing = s.query(Video).filter_by(
                platform_id=r["platform_id"]).one_or_none()
            if existing:
                existing.views = max(existing.views or 0, r["views"])
                existing.likes = r["likes"]
                existing.comments = r["comments"]
                existing.title = r["title"] or existing.title
                existing.thumbnail = r["thumbnail"] or existing.thumbnail
                updated += 1
            else:
                s.add(Video(**r))
                added += 1
        s.commit()
    return added, updated
