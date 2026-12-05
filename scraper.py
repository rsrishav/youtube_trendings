"""Collects YouTube's most-popular (trending) videos per country via the YouTube Data API v3."""
import csv
import os
import time
from pathlib import Path

import requests

API_URL = "https://www.googleapis.com/youtube/v3/videos"
SNIPPET_FEATURES = ["title", "publishedAt", "channelId", "channelTitle", "categoryId"]
HEADER = ["video_id"] + SNIPPET_FEATURES + [
    "trending_date", "tags", "view_count", "likes", "dislikes", "comment_count",
    "thumbnail_link", "comments_disabled", "ratings_disabled", "description",
]
# Kept out of fields to match the format of the existing dataset files.
UNSAFE_CHARACTERS = ["\n", '"']


class ScrapeError(RuntimeError):
    pass


def read_country_codes(path):
    with open(path) as f:
        return [line.strip() for line in f if line.strip()]


def clean(value):
    value = str(value)
    for ch in UNSAFE_CHARACTERS:
        value = value.replace(ch, "")
    return value


def api_request(session, api_key, country_code, page_token=None, retries=3):
    params = {
        "part": "id,statistics,snippet",
        "chart": "mostPopular",
        "regionCode": country_code,
        "maxResults": 50,
        "key": api_key,
    }
    if page_token:
        params["pageToken"] = page_token
    for attempt in range(1, retries + 1):
        resp = session.get(API_URL, params=params, timeout=30)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 503) and attempt < retries:
            time.sleep(10 * attempt)
            continue
        try:
            reason = resp.json()["error"]["message"]
        except Exception:
            reason = resp.text[:200]
        raise ScrapeError(f"{country_code}: HTTP {resp.status_code}: {reason}")


def video_to_row(video, trending_date):
    if "statistics" not in video:  # usually a deleted video
        return None
    snippet = video["snippet"]
    stats = video["statistics"]
    ratings_disabled = "likeCount" not in stats
    comments_disabled = "commentCount" not in stats
    row = [video["id"]] + [snippet.get(f, "") for f in SNIPPET_FEATURES] + [
        trending_date,
        "|".join(snippet.get("tags", ["[None]"])),
        stats.get("viewCount", 0),
        stats.get("likeCount", 0),
        0,  # dislikes: hidden by YouTube since 13-Dec-2021
        stats.get("commentCount", 0),
        snippet.get("thumbnails", {}).get("default", {}).get("url", ""),
        comments_disabled,
        ratings_disabled,
        snippet.get("description", ""),
    ]
    return [clean(v) for v in row]


def get_country_rows(session, api_key, country_code):
    trending_date = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
    rows, token = [], None
    while True:
        page = api_request(session, api_key, country_code, token)
        for video in page.get("items", []):
            row = video_to_row(video, trending_date)
            if row:
                rows.append(row)
        token = page.get("nextPageToken")
        if not token:
            return rows


def write_rows(output_dir, country_code, rows):
    path = Path(output_dir) / f"{country_code}_youtube_trending_data.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        if new_file:  # unquoted, like the header in the existing Kaggle files
            f.write(",".join(HEADER) + "\n")
        writer.writerows(rows)
    print(f"[INFO] {country_code}: wrote {len(rows)} rows -> {path}")


def last_trending_date(path):
    """trending_date of the last row in a CSV, read from the file's tail (files are 300+ MB)."""
    if not path.exists():
        return None
    with open(path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 1_000_000))
        tail = f.read().decode("utf-8", errors="replace")
    # Rows start with "<video_id>","...; trending_date is a quoted ISO date in column 7.
    lines = [l for l in tail.split("\n") if l.startswith('"')]
    for line in reversed(lines):
        try:
            row = next(csv.reader([line.replace("\0", "")]))
        except csv.Error:
            continue
        if len(row) == len(HEADER):
            return row[6]
    return None


def scrap(output_dir="datasets", codes_path="country_codes.txt"):
    """Scrape every country first, then write; nothing is written if any country fails.

    Countries whose file already ends with today's trending_date are skipped, so a second
    run on the same UTC day adds no duplicates. Returns the number of countries written.
    """
    api_key = os.environ["YT_API_KEY"]
    today = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
    session = requests.Session()
    results = {}
    for code in read_country_codes(codes_path):
        path = Path(output_dir) / f"{code}_youtube_trending_data.csv"
        if last_trending_date(path) == today:
            print(f"[INFO] {code}: already has rows for {today[:10]}, skipping.")
            continue
        results[code] = get_country_rows(session, api_key, code)
        if not results[code]:
            raise ScrapeError(f"{code}: API returned no videos")
    for code, rows in results.items():
        write_rows(output_dir, code, rows)
    return len(results)


if __name__ == "__main__":
    scrap(output_dir=os.environ.get("OUTPUT_DIR", "local_output"))
