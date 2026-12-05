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
    names, token = [], None
    while True:
        res = api.dataset_list_files(DATASET_NAME, page_token=token, page_size=100)
        names += [f.name for f in res.files]
        token = getattr(res, "next_page_token", None) or getattr(res, "nextPageToken", None)
        if not token:
            return names


def download_dataset(api, folder):
    # The whole-dataset zip endpoint returns 404 for this dataset, so fetch file by file.
    # Kaggle serves large files zipped under the original name; unpack those in place.
    for name in list_dataset_files(api):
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


def main():
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    print("[INFO] Kaggle API authenticated.")

    clear_dir(DATA_FOLDER)
    download_dataset(api, DATA_FOLDER)
    csvs = list(DATA_FOLDER.glob("*_youtube_trending_data.csv"))
    if not csvs:
        raise RuntimeError("Kaggle download produced no CSV files; refusing to upload.")
    print(f"[INFO] Dataset downloaded ({len(csvs)} CSV files).")

    scraper.scrap(output_dir=str(DATA_FOLDER))

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    api.dataset_create_version(
        str(DATA_FOLDER),
        f"Dataset updated till (UTC): {now}",
        convert_to_csv=True,
        delete_old_versions=False,
        dir_mode="zip",
    )
    print("[INFO] Dataset uploaded.")
    clear_dir(DATA_FOLDER)


if __name__ == "__main__":
    main()
