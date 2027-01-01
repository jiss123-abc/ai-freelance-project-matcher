"""Build the local institution suggestion index.

Sources:
- AISHE files supplied under data/aishe/ (all states and union territories).
- Hipo university-domains-list world_universities_and_domains.json:
  https://github.com/Hipo/university-domains-list

Generated data files live under ignored paths and are not committed.
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.institutions import (  # noqa: E402
    DEFAULT_AISHE_DIR,
    InstitutionIndex,
    combine_institutions,
    institution_cache_path,
    load_aishe_institutions,
    save_institution_index,
)

WORLD_URL = (
    "https://raw.githubusercontent.com/Hipo/"
    "university-domains-list/master/"
    "world_universities_and_domains.json"
)
WORLD_PATH = (
    ROOT_DIR
    / "data"
    / "institutions"
    / "world_universities_and_domains.json"
)
OUTPUT_PATH = (
    ROOT_DIR / "data" / "institutions" / "institutions.json"
)
USER_AGENT = "freelance-project-matcher-setup/1.0"


def download_world_data(output_path=WORLD_PATH):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        WORLD_URL, headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    output_path.write_bytes(data)
    return output_path


def ensure_world_data(
    world_path=WORLD_PATH, refresh=False
):
    world_path = Path(world_path)
    if refresh or not world_path.exists():
        download_world_data(world_path)
    return world_path


def load_world_institutions(world_path=WORLD_PATH):
    payload = json.loads(
        Path(world_path).read_text(encoding="utf-8")
    )
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def write_institution_index(
    aishe_dir=DEFAULT_AISHE_DIR,
    world_path=WORLD_PATH,
    output_path=OUTPUT_PATH,
    refresh_world=False,
):
    world_path = ensure_world_data(
        world_path, refresh=refresh_world
    )
    aishe_records, messages = load_aishe_institutions(aishe_dir)
    world_records = load_world_institutions(world_path)
    records, counts = combine_institutions(
        aishe_records, world_records
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(records, ensure_ascii=False),
        encoding="utf-8",
    )
    save_institution_index(
        InstitutionIndex(records),
        institution_cache_path(output_path),
    )
    return output_path, counts, messages


def main():
    output_path, counts, messages = write_institution_index()
    for message in messages:
        print(message)
    print(
        f"Wrote {counts['total']} institutions to {output_path} "
        f"(India: {counts['india']}, Kerala: {counts['kerala']}, "
        f"outside India: {counts['outside_india']})."
    )
    print(
        "Source breakdown: "
        f"AISHE India {counts['aishe_india']} "
        f"(Kerala {counts['aishe_kerala']}), "
        f"Hipo India added {counts['world_india_added']}, "
        f"Hipo India duplicates removed "
        f"{counts['world_india_duplicates_removed']}, "
        f"Hipo outside India {counts['world_outside_india']}."
    )


if __name__ == "__main__":
    main()
