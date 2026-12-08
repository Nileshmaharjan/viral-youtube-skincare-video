# Viral Skincare Videos

One page showing recent high-view skincare / K-beauty videos from YouTube:
thumbnails, view counts, inline preview, filters, CSV export, daily refresh.

## Cost

Free. The YouTube Data API v3 gives 10,000 quota units a day at no charge and
needs no billing account. A search costs 100 units and a stats lookup costs 1,
so one pass over the 18 keywords costs about 1,800 units, roughly five full
scrapes a day. Hosting on Render's free tier is also $0.

## Why YouTube only

TikTok and Instagram have no free public search API. TikTok serves a CAPTCHA
to automated browsers and blocks yt-dlp's signed-API path, and Instagram has
no logged-out hashtag feed. Both are reachable only through a paid scraping
service such as Apify, which is also a terms-of-service question. This tool
sticks to YouTube's official API, which has neither problem.

## Run locally

```bash
cp .env.example .env            # put your key in YOUTUBE_API_KEY
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scraper.py --days 14 --min-views 30000
.venv/bin/uvicorn main:app
```

Open http://localhost:8000

Or `docker compose up --build`.

## Deploy free

Three free accounts, none needing a card: GitHub, Neon (Postgres), Render
(hosting).

1. **Database first.** Create a free Postgres at neon.tech and copy its
   connection string. Do not use Render's own free Postgres: it expires 30
   days after creation and is then deleted. Neon's free database runs
   indefinitely.
2. **Push this folder to a GitHub repo.** `.env` is gitignored, so your API
   key stays local.
3. **Render: New > Blueprint**, point it at the repo, it reads `render.yaml`.
   Set `YOUTUBE_API_KEY` and paste the Neon string into `DATABASE_URL`.
   Copy the generated `REFRESH_TOKEN`.
4. **Add repo Actions secrets** `APP_URL` (your Render URL) and
   `REFRESH_TOKEN`. The workflow in `.github/workflows/refresh.yml` wakes the
   service and scrapes at 06:00 Seoul time.

Why the cron lives in GitHub rather than the app: a free Render service
sleeps after 15 minutes idle, so an in-process scheduler would not reliably
fire. On a machine that stays up, set `REFRESH_CRON_HOUR=6` and skip Actions.

Free-tier edges worth knowing: the service sleeps after 15 minutes and takes
about a minute to wake, and free web services are capped at 750 hours a
month across the workspace.

## Tuning

`KEYWORDS` at the top of `scraper.py` drives everything, English and Korean
both. `YOUTUBE_REGION=KR` biases results toward Korea; use `US` or blank for
a global view. `--pages 2` doubles depth per keyword and doubles quota cost.

## API

| Route | Purpose |
|---|---|
| `GET /api/videos` | `format`, `days`, `min_views`, `q`, `sort`, `page` |
| `GET /api/stats` | count and last refresh time |
| `GET /api/export.csv` | same filters, downloads a CSV |
| `POST /api/refresh` | starts a scrape, needs `X-Refresh-Token` when set |
| `GET /healthz` | health check |

Videos are stored permanently, so view counts refresh on later scrapes and
nothing drops off when it stops trending.
