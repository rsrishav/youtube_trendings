"""Download the Kaggle dataset, append today's trending videos, upload a new version."""
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import scraper

DATASET_NAME = "rsrishav/youtube-trending-video-dataset"
DATA_FOLDER = Path("datasets")
METADATA = "dataset-metadata.json"


def clear_dir(folder):
    for item in folder.iterdir():
        if item.name == METADATA:
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()


def list_dataset_files(api):
    """Return {file name: size in bytes as Kaggle lists it}, following every page."""
    files, token = {}, None
    while True:
        res = api.dataset_list_files(DATASET_NAME, page_token=token, page_size=100)
        for f in res.files:
            files[f.name] = getattr(f, "total_bytes", None) or getattr(f, "totalBytes", None)
        token = getattr(res, "next_page_token", None) or getattr(res, "nextPageToken", None)
        if not token:
            return files


def verify_download(folder, expected, country_codes):
    """Guard the history: every country CSV must be present and exactly the size Kaggle lists."""
    problems = []
    for cc in country_codes:
        if f"{cc}_youtube_trending_data.csv" not in expected:
            problems.append(f"{cc}: no CSV listed on Kaggle")
    for name, size in expected.items():
        path = folder / name
        if not path.exists():
            problems.append(f"{name}: missing after download")
        elif not size:
            problems.append(f"{name}: Kaggle listed no size, cannot verify")
        elif path.stat().st_size != size:
            problems.append(f"{name}: {path.stat().st_size:,} bytes, Kaggle lists {size:,}")
    if problems:
        raise RuntimeError("Download incomplete; refusing to upload:\n  " + "\n  ".join(problems))
    print(f"[INFO] Download verified: {len(expected)} files match Kaggle sizes.")


def download_dataset(api, folder):
    # The whole-dataset zip endpoint returns 404 for this dataset, so fetch file by file.
    # Kaggle serves large files zipped under the original name; unpack those in place.
    expected = list_dataset_files(api)
    for name in expected:
        api.dataset_download_file(DATASET_NAME, name, path=str(folder), quiet=True)
        path = folder / name
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                members = zf.namelist()
                if members != [name]:
                    raise RuntimeError(f"Unexpected zip contents for {name}: {members}")
                tmp = folder / (name + ".unzipping")
                with zf.open(name) as src, open(tmp, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            tmp.replace(path)
        print(f"[INFO] Downloaded {name} ({path.stat().st_size:,} bytes)")
    return expected


VERSION_NOTE = "Dataset updated till (UTC): "


def latest_version_note():
    """Notes of the newest Kaggle version (one small request), or None if unavailable."""
    import os
    import requests

    try:
        resp = requests.get(
            f"https://www.kaggle.com/api/v1/datasets/view/{DATASET_NAME}",
            auth=(os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"]),
            timeout=30,
        )
        resp.raise_for_status()
        versions = resp.json().get("versions") or []
        newest = max(versions, key=lambda v: v.get("versionNumber", 0))
        return newest.get("versionNotes")
    except Exception as e:  # never block a run on this shortcut
        print(f"[WARN] Could not read latest Kaggle version ({e}); doing a full run.")
        return None


def main():
    # Several scheduled runs a day make sure one gets through; once today's version
    # exists, the others stop here instead of downloading 4.5 GB.
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    note = latest_version_note()
    if note and note.startswith(VERSION_NOTE + today):
        print(f"[INFO] Today's version is already on Kaggle ({note!r}); nothing to do.")
        return

    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    print("[INFO] Kaggle API authenticated.")

    clear_dir(DATA_FOLDER)
    expected = download_dataset(api, DATA_FOLDER)
    verify_download(DATA_FOLDER, expected, scraper.read_country_codes("country_codes.txt"))

    written = scraper.scrap(output_dir=str(DATA_FOLDER))
    if not written:
        print("[INFO] Today's rows are already in every file; nothing to upload.")
        clear_dir(DATA_FOLDER)
        return

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    api.dataset_create_version(
        str(DATA_FOLDER),
        VERSION_NOTE + now,
        convert_to_csv=True,
        delete_old_versions=False,
        dir_mode="zip",
    )
    print("[INFO] Dataset uploaded.")
    clear_dir(DATA_FOLDER)


if __name__ == "__main__":
    main()
