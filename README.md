# YouTube Trendings
![forthebadge made-with-python](http://ForTheBadge.com/images/badges/made-with-python.svg)

[![Dataset](https://github.com/rsrishav/youtube_trendings/actions/workflows/main.yml/badge.svg?branch=main)](https://github.com/rsrishav/youtube_trendings/actions/workflows/main.yml)

Collects YouTube's daily trending videos for 11 countries and appends them to the
Kaggle dataset **[YouTube Trending Video Dataset (updated daily)](https://www.kaggle.com/datasets/rsrishav/youtube-trending-video-dataset)**,
a historical record going back to August 2020.

## How it works

A GitHub Actions workflow ([`.github/workflows/main.yml`](.github/workflows/main.yml)) is scheduled four times a day
(11:23, 14:47, 18:13 and 21:37 UTC). GitHub's scheduler is best-effort and can delay or drop runs, so the extra
slots make sure at least one run gets through each day. A run first checks the newest Kaggle version's notes; if
today's version is already there, it stops in about a second. Otherwise it does a full update:

1. **Download** the current dataset from Kaggle, file by file (`main.py`).
2. **Verify** every country's CSV is present and matches the size Kaggle lists. Otherwise stop without uploading, so the history is never replaced by a partial file.
3. **Scrape** the `mostPopular` chart for each country in [`country_codes.txt`](country_codes.txt) through the YouTube Data API v3 (`scraper.py`), up to 200 videos per country.
4. **Append** the new rows to the end of each country's CSV. Countries that already have rows for today are skipped, so a second run on the same day adds no duplicates.
5. **Upload** the result as a new Kaggle dataset version. Old versions are kept.

If any country fails to scrape, nothing is written or uploaded. A keepalive step stops GitHub from switching off the schedule after 60 days without commits.

## Data format

One `{CC}_youtube_trending_data.csv` per country, plus a `{CC}_category_id.json` category lookup.
Every field is double-quoted. Line breaks and double quotes are removed from text fields, and tags are joined with `|`.

| Column | Description |
|---|---|
| `video_id` | YouTube video ID |
| `title`, `publishedAt`, `channelId`, `channelTitle`, `categoryId` | from the video snippet |
| `trending_date` | UTC day the video was collected (`YYYY-MM-DDT00:00:00Z`) |
| `tags` | pipe-separated, `[None]` if none |
| `view_count`, `likes`, `comment_count` | statistics at collection time |
| `dislikes` | always `0` since 13 Dec 2021 (YouTube made dislikes private) |
| `thumbnail_link` | default thumbnail URL |
| `comments_disabled`, `ratings_disabled` | `True` / `False` |
| `description` | video description |

## Data notes

- **Gap:** no data from 16 Apr 2024 to 4 Dec 2026. Collection resumed on 5 Dec 2026. Trending lists can't be fetched for past dates, so the gap is permanent.
- **Source change (21 Jul 2025):** YouTube retired its Trending page. The API's `mostPopular` chart now returns videos from the Trending Music, Movies and Gaming charts instead of "Trending Now". Rows from 5 Dec 2026 on aren't directly comparable with earlier rows.
- **View counts:** YouTube changed how views are counted (Shorts starts and replays from 31 Mar 2025, co-views from 16 Nov 2026), so `view_count` isn't directly comparable across those dates.

## Setup

Repository secrets used by the workflow:

| Secret | Value |
|---|---|
| `YT_API_KEY` | YouTube Data API v3 key (Google Cloud console → APIs & Services → Credentials) |
| `KAGGLE_USERNAME` | Kaggle username |
| `KAGGLE_KEY` | Kaggle **legacy** API key (Kaggle → Settings → API Tokens → Create Legacy API Key). The pinned `kaggle==1.7.4.5` doesn't support the newer `KGAT_` tokens. |

To trigger a run by hand: Actions → Update_Dataset → **Run workflow**.

### Running locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Put the three values above in a `.env` file (gitignored), then:

```bash
set -a && . ./.env && set +a && OUTPUT_DIR=local_output .venv/bin/python scraper.py
```

That only scrapes into `local_output/`. `python main.py` runs the full download, scrape and upload, and **publishes a new Kaggle version**.

## License

Code: see [LICENSE](LICENSE). Dataset: CC0-1.0.
