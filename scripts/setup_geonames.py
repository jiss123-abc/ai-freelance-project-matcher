"""Download GeoNames place data and build the local type-ahead index.

Data source: GeoNames (https://www.geonames.org/), licensed under CC BY 4.0.
The downloaded files and generated index live under data/geonames/ and are
ignored by Git.
"""

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.places import (  # noqa: E402
    PlacesIndex,
    build_place_index,
    count_place_groups,
    index_cache_path,
    save_places_index,
)

CITIES_ZIP_URL = (
    "https://download.geonames.org/export/dump/cities1000.zip"
)
INDIA_ZIP_URL = "https://download.geonames.org/export/dump/IN.zip"
ADMIN1_URL = (
    "https://download.geonames.org/export/dump/admin1CodesASCII.txt"
)
ADMIN2_URL = (
    "https://download.geonames.org/export/dump/admin2Codes.txt"
)
COUNTRY_URL = (
    "https://download.geonames.org/export/dump/countryInfo.txt"
)
OUTPUT_PATH = ROOT_DIR / "data" / "geonames" / "places.json"
USER_AGENT = "freelance-project-matcher-setup/1.0"


def download_bytes(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def download_text(url):
    return download_bytes(url).decode("utf-8", errors="replace")


def download_zip_text(url, member_name):
    archive_bytes = download_bytes(url)
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        return archive.read(member_name).decode(
            "utf-8", errors="replace"
        )


def download_cities_text(url=CITIES_ZIP_URL):
    return download_zip_text(url, "cities1000.txt")


def download_india_text(url=INDIA_ZIP_URL):
    return download_zip_text(url, "IN.txt")


def write_place_index(output_path=OUTPUT_PATH):
    cities_text = download_cities_text()
    india_text = download_india_text()
    admin1_text = download_text(ADMIN1_URL)
    admin2_text = download_text(ADMIN2_URL)
    countries_text = download_text(COUNTRY_URL)

    labels = build_place_index(
        cities_text,
        admin1_text,
        countries_text,
        india_text=india_text,
        admin2_text=admin2_text,
    )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(labels, ensure_ascii=False),
        encoding="utf-8",
    )
    save_places_index(
        PlacesIndex(labels), index_cache_path(output_path)
    )
    return output_path, count_place_groups(labels)


def main():
    output_path, counts = write_place_index()
    print(
        f"Wrote {counts['total']} places to {output_path} "
        f"(Kerala: {counts['kerala']}, "
        f"India total: {counts['india']}, "
        f"outside India: {counts['outside_india']})."
    )


if __name__ == "__main__":
    main()
