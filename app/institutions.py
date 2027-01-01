import csv
import json
import pickle
import re
from array import array
from pathlib import Path

from .places import normalize_search, tokenize_search

DEFAULT_INSTITUTIONS_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "institutions"
    / "institutions.json"
)
DEFAULT_AISHE_DIR = (
    Path(__file__).resolve().parents[1] / "data" / "aishe"
)

_INDEX_CACHE_VERSION = 1
_COLUMN_SCAN_LIMIT = 30
_AISHE_EXTENSIONS = {".csv", ".xlsx", ".xls"}
_AISHE_EXPECTED_GROUPS = (
    ("universities", ("univers",)),
    ("colleges", ("college",)),
    ("standalone institutes", ("standalone", "stand-alone")),
)


def _normalize_header(value):
    return re.sub(
        r"[^a-z0-9]+", " ", str(value or "").strip().casefold()
    ).strip()


_HEADER_ALIASES = {
    "name": (
        "institution name",
        "institute name",
        "university name",
        "college name",
        "name of institution",
        "name of the institution",
        "name of university",
        "name of the university",
        "name of college",
        "name of the college",
        "name of institute",
        "name of the institute",
        "institution",
        "aishe institution name",
        "aishe name",
        "name",
    ),
    "state": (
        "state",
        "state name",
        "state ut",
        "state or ut",
        "state union territory",
        "state ut name",
        "state name as per aishe",
        "name of state",
        "state ut name",
    ),
    "district": (
        "district",
        "district name",
        "district as per aishe",
        "name of district",
        "district1",
    ),
    "type": (
        "institution type",
        "institute type",
        "type of institution",
        "type of institute",
        "university type",
        "college type",
        "type",
        "category",
    ),
}
_ALIAS_TO_FIELD = {
    _normalize_header(alias): field
    for field, aliases in _HEADER_ALIASES.items()
    for alias in aliases
}


def _cell_text(value):
    if value is None:
        return ""
    return str(value).strip()


def _read_csv_tables(path):
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with Path(path).open(
                "r", encoding=encoding, newline=""
            ) as handle:
                rows = [
                    [_cell_text(value) for value in row]
                    for row in csv.reader(handle)
                ]
            return [("csv", rows)]
        except UnicodeDecodeError:
            continue
    return [("csv", [])]


def _read_xlsx_tables(path):
    try:
        import openpyxl
    except ImportError as error:
        raise RuntimeError(
            "Reading .xlsx AISHE files requires openpyxl."
        ) from error

    workbook = openpyxl.load_workbook(
        filename=path, read_only=True, data_only=True
    )
    try:
        tables = []
        for worksheet in workbook.worksheets:
            rows = [
                [_cell_text(value) for value in row]
                for row in worksheet.iter_rows(values_only=True)
            ]
            tables.append((worksheet.title, rows))
        return tables
    finally:
        workbook.close()


def _read_xls_tables(path):
    try:
        import xlrd
    except ImportError as error:
        raise RuntimeError(
            "Reading .xls AISHE files requires xlrd."
        ) from error

    workbook = xlrd.open_workbook(str(path))
    tables = []
    for sheet in workbook.sheets():
        rows = []
        for row_index in range(sheet.nrows):
            row = []
            for column_index in range(sheet.ncols):
                value = sheet.cell_value(row_index, column_index)
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                row.append(_cell_text(value))
            rows.append(row)
        tables.append((sheet.name, rows))
    return tables


def _read_aishe_tables(path):
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        return _read_csv_tables(path)
    if suffix == ".xlsx":
        return _read_xlsx_tables(path)
    if suffix == ".xls":
        return _read_xls_tables(path)
    return []


def _map_headers(row):
    mapping = {}
    for index, value in enumerate(row):
        field = _ALIAS_TO_FIELD.get(_normalize_header(value))
        if field and field not in mapping:
            mapping[field] = index
    return mapping


def _find_header(rows):
    best = None
    for row_index, row in enumerate(rows[:_COLUMN_SCAN_LIMIT]):
        mapping = _map_headers(row)
        if "name" not in mapping:
            continue
        has_location = "state" in mapping or "district" in mapping
        score = len(mapping) + (2 if has_location else 0)
        if best is None or score > best[0]:
            best = (
                score,
                row_index,
                mapping,
                [
                    _cell_text(value)
                    for value in row
                    if _cell_text(value)
                ],
            )
    if best is None:
        return None
    _, row_index, mapping, headers = best
    if "state" not in mapping and "district" not in mapping:
        return None
    return row_index, mapping, headers


def _value_at(row, mapping, field):
    index = mapping.get(field)
    if index is None or index >= len(row):
        return ""
    return _cell_text(row[index])


def _missing_aishe_group_messages(aishe_dir, files):
    directory_exists = Path(aishe_dir).exists()
    messages = []
    if not directory_exists:
        messages.append(f"AISHE directory missing: {aishe_dir}")

    names = [path.name.casefold() for path in files]
    for label, keywords in _AISHE_EXPECTED_GROUPS:
        found = any(
            any(keyword in name for keyword in keywords)
            for name in names
        )
        if not found:
            messages.append(
                f"AISHE {label} file missing from {aishe_dir} "
                f"(filename should contain: {', '.join(keywords)})"
            )
    return messages


def load_aishe_institutions(aishe_dir=None):
    """Read every supported AISHE file under data/aishe/."""
    aishe_dir = (
        Path(aishe_dir) if aishe_dir is not None else DEFAULT_AISHE_DIR
    )
    messages = []
    if not aishe_dir.exists():
        messages.extend(_missing_aishe_group_messages(aishe_dir, []))
        return [], messages

    files = sorted(
        path
        for path in aishe_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() in _AISHE_EXTENSIONS
        and not path.name.startswith("~$")
    )
    messages.extend(_missing_aishe_group_messages(aishe_dir, files))
    if not files:
        return [], messages

    records = []
    seen = {}
    for path in files:
        try:
            tables = _read_aishe_tables(path)
        except Exception as error:
            messages.append(
                f"Could not read AISHE file {path.name}: {error}"
            )
            continue

        file_record_count = 0
        for sheet_name, rows in tables:
            if not rows:
                continue
            header = _find_header(rows)
            if header is None:
                first_row = next(
                    (
                        row
                        for row in rows
                        if any(_cell_text(value) for value in row)
                    ),
                    [],
                )
                columns = [
                    _cell_text(value)
                    for value in first_row
                    if _cell_text(value)
                ]
                suffix = (
                    f" [{sheet_name}]"
                    if sheet_name and sheet_name != "csv"
                    else ""
                )
                messages.append(
                    f"No recognised AISHE header in {path.name}"
                    f"{suffix}; columns seen: {columns}"
                )
                continue

            header_index, mapping, headers = header
            suffix = (
                f" [{sheet_name}]"
                if sheet_name and sheet_name != "csv"
                else ""
            )
            messages.append(
                f"{path.name}{suffix} columns: {headers}"
            )

            for row in rows[header_index + 1 :]:
                if not any(_cell_text(value) for value in row):
                    continue
                name = _value_at(row, mapping, "name")
                if not name:
                    continue
                record = {
                    "name": name,
                    "district": _value_at(
                        row, mapping, "district"
                    ),
                    "state": _value_at(row, mapping, "state"),
                    "country": "India",
                    "institution_type": _value_at(
                        row, mapping, "type"
                    ),
                }
                key = (
                    _name_key(record["name"]),
                    _location_key(record["state"]),
                    _location_key(record["district"]),
                )
                existing = seen.get(key)
                if existing is None:
                    seen[key] = record
                    records.append(record)
                else:
                    for field in (
                        "district",
                        "state",
                        "institution_type",
                    ):
                        if not existing[field] and record[field]:
                            existing[field] = record[field]
                file_record_count += 1
        if file_record_count == 0:
            messages.append(
                f"No institution rows imported from {path.name}"
            )

    return records, messages


def _name_key(value):
    return " ".join(tokenize_search(value or ""))


def _location_key(value):
    return normalize_search(value or "").strip()


def is_kerala_state(state):
    return "kerala" in tokenize_search(state or "")


def _is_india(country, alpha_two_code=""):
    return (
        normalize_search(country or "").strip() == "india"
        or str(alpha_two_code or "").strip().upper() == "IN"
    )


def build_institution_record(
    name,
    district="",
    state="",
    country="India",
    institution_type="",
):
    name = _cell_text(name)
    district = _cell_text(district)
    state = _cell_text(state)
    country = _cell_text(country)
    institution_type = _cell_text(institution_type)
    if _is_india(country):
        country = "India"
        priority = 0 if is_kerala_state(state) else 1
    else:
        priority = 2

    if priority in (0, 1):
        location_parts = [
            part for part in (district, state) if part
        ]
        if not location_parts:
            location_parts = ["India"]
        label = f"{name} - {', '.join(location_parts)}"
    else:
        location_parts = [
            part for part in (state, country) if part
        ]
        label = f"{name} - {', '.join(location_parts)}"

    if institution_type:
        label = f"{label} ({institution_type})"

    return {
        "name": name,
        "district": district,
        "state": state,
        "country": country,
        "institution_type": institution_type,
        "priority": priority,
        "label": label,
    }


def _record_sort_key(record):
    return (
        record["priority"],
        record["name"].casefold(),
        record["state"].casefold(),
        record["district"].casefold(),
    )


def combine_institutions(aishe_records, world_records):
    """Merge AISHE and Hipo records, removing Hipo India duplicates."""
    aishe_by_key = {}
    for raw in aishe_records:
        name = _cell_text(raw.get("name"))
        if not name:
            continue
        record = build_institution_record(
            name=name,
            district=raw.get("district", ""),
            state=raw.get("state", ""),
            country=raw.get("country", "India"),
            institution_type=raw.get("institution_type", ""),
        )
        key = (
            _name_key(record["name"]),
            _location_key(record["state"]),
            _location_key(record["district"]),
        )
        existing = aishe_by_key.get(key)
        if existing is None:
            aishe_by_key[key] = record
        else:
            for field in (
                "district",
                "state",
                "institution_type",
            ):
                if not existing[field] and record[field]:
                    existing[field] = record[field]

    aishe_list = list(aishe_by_key.values())
    aishe_states_by_name = {}
    for record in aishe_list:
        aishe_states_by_name.setdefault(
            _name_key(record["name"]), set()
        ).add(_location_key(record["state"]))

    world_seen = set()
    world_added = []
    duplicate_india_removed = 0
    world_india_added = 0
    for raw in world_records:
        name = _cell_text(raw.get("name"))
        if not name:
            continue
        alpha_code = raw.get("alpha_two_code", "")
        country = _cell_text(raw.get("country"))
        if _is_india(country, alpha_code):
            country = "India"
        state = _cell_text(raw.get("state-province"))
        record = build_institution_record(
            name=name,
            state=state,
            country=country,
        )
        world_key = (
            _name_key(record["name"]),
            _location_key(record["country"]),
            _location_key(record["state"]),
        )
        if world_key in world_seen:
            continue
        world_seen.add(world_key)

        if record["priority"] in (0, 1):
            name_key = _name_key(record["name"])
            state_key = _location_key(record["state"])
            aishe_states = aishe_states_by_name.get(name_key)
            if aishe_states is not None:
                if (
                    not state_key
                    or not aishe_states
                    or "" in aishe_states
                    or state_key in aishe_states
                ):
                    duplicate_india_removed += 1
                    continue
            world_india_added += 1
        world_added.append(record)

    all_records = sorted(
        aishe_list + world_added, key=_record_sort_key
    )
    counts = count_institution_groups(all_records)
    counts.update(
        {
            "aishe_india": len(aishe_list),
            "aishe_kerala": sum(
                1 for record in aishe_list if record["priority"] == 0
            ),
            "world_india_added": world_india_added,
            "world_india_duplicates_removed": (
                duplicate_india_removed
            ),
            "world_outside_india": sum(
                1 for record in world_added if record["priority"] == 2
            ),
        }
    )
    return all_records, counts


def count_institution_groups(records):
    total = len(records)
    india = sum(
        1
        for record in records
        if normalize_search(record.get("country", "")).strip()
        == "india"
    )
    kerala = sum(
        1 for record in records if record.get("priority") == 0
    )
    return {
        "total": total,
        "india": india,
        "kerala": kerala,
        "outside_india": total - india,
    }


class InstitutionIndex:
    __slots__ = ("records", "search_texts", "prefix_buckets")

    def __init__(
        self, records, search_texts=None, prefix_buckets=None
    ):
        if search_texts is not None and prefix_buckets is not None:
            self.records = tuple(records)
            self.search_texts = tuple(search_texts)
            self.prefix_buckets = prefix_buckets
            return

        cleaned = []
        for raw in records:
            if not isinstance(raw, dict):
                continue
            name = _cell_text(raw.get("name"))
            if not name:
                continue
            if "label" in raw and "priority" in raw:
                cleaned.append(dict(raw))
            else:
                cleaned.append(
                    build_institution_record(
                        name=name,
                        district=raw.get("district", ""),
                        state=raw.get("state", ""),
                        country=raw.get("country", "India"),
                        institution_type=raw.get(
                            "institution_type", ""
                        ),
                    )
                )
        cleaned.sort(key=_record_sort_key)
        self.records = tuple(cleaned)

        search_texts = []
        prefix_buckets = {}
        for index, record in enumerate(self.records):
            searchable = " ".join(
                part
                for part in (
                    record.get("name", ""),
                    record.get("district", ""),
                    record.get("state", ""),
                    record.get("country", ""),
                    record.get("institution_type", ""),
                )
                if part
            )
            tokens = tokenize_search(searchable)
            search_texts.append(" ".join(tokens))
            for token in set(tokens):
                if len(token) < 2:
                    continue
                prefix = token[:2]
                bucket = prefix_buckets.get(prefix)
                if bucket is None:
                    bucket = array("I")
                    prefix_buckets[prefix] = bucket
                bucket.append(index)

        self.search_texts = tuple(search_texts)
        self.prefix_buckets = prefix_buckets


def institution_cache_path(index_path):
    index_path = Path(index_path)
    return index_path.with_name(
        index_path.stem + "_index" + index_path.suffix + ".pkl"
    )


def save_institution_index(index, cache_path):
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = cache_path.with_name(cache_path.name + ".tmp")
    payload = (
        _INDEX_CACHE_VERSION,
        index.records,
        index.search_texts,
        index.prefix_buckets,
    )
    with temporary_path.open("wb") as handle:
        pickle.dump(
            payload, handle, protocol=pickle.HIGHEST_PROTOCOL
        )
    temporary_path.replace(cache_path)


def _load_prebuilt_institution_index(index_path):
    cache_path = institution_cache_path(index_path)
    try:
        if (
            cache_path.stat().st_mtime_ns
            < Path(index_path).stat().st_mtime_ns
        ):
            return None
        with cache_path.open("rb") as handle:
            payload = pickle.load(handle)
    except (
        OSError,
        EOFError,
        ValueError,
        TypeError,
        AttributeError,
        ImportError,
        pickle.PickleError,
    ):
        return None

    if not isinstance(payload, tuple) or len(payload) != 4:
        return None
    version, records, search_texts, prefix_buckets = payload
    if version != _INDEX_CACHE_VERSION:
        return None
    if not isinstance(search_texts, (list, tuple)):
        return None
    if not isinstance(prefix_buckets, dict):
        return None
    if len(records) != len(search_texts):
        return None
    return InstitutionIndex(records, search_texts, prefix_buckets)


def _load_institution_records(path_text):
    try:
        payload = json.loads(
            Path(path_text).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return ()
    if isinstance(payload, dict):
        payload = payload.get("institutions", [])
    if not isinstance(payload, list):
        return ()
    return tuple(
        item for item in payload if isinstance(item, dict)
    )


_INSTITUTION_INDEX_CACHE = {}


def load_institution_index(path=None):
    path = (
        Path(path) if path is not None else DEFAULT_INSTITUTIONS_PATH
    )
    key = str(path.resolve())
    index = _INSTITUTION_INDEX_CACHE.get(key)
    if index is None:
        index = _load_prebuilt_institution_index(key)
        if index is None:
            index = InstitutionIndex(_load_institution_records(key))
        _INSTITUTION_INDEX_CACHE[key] = index
    return index


def _matches_prefix_terms(tokens, terms):
    return all(
        any(token.startswith(term) for token in tokens)
        for term in terms
    )


def search_institutions(index, query, limit=10):
    raw_query = (query or "").strip()
    if len(raw_query) < 2 or limit <= 0:
        return []
    terms = tokenize_search(raw_query)
    if not terms:
        return []

    candidate_lists = []
    for term in terms:
        if len(term) < 2:
            candidate_lists.append(range(len(index.records)))
            continue
        bucket = index.prefix_buckets.get(term[:2])
        if not bucket:
            return []
        candidate_lists.append(bucket)
    candidates = min(candidate_lists, key=len)

    results = []
    for item_index in candidates:
        tokens = index.search_texts[item_index].split()
        if not _matches_prefix_terms(tokens, terms):
            continue
        record = index.records[item_index]
        results.append(
            {
                "value": record["name"],
                "label": record["label"],
                "name": record["name"],
                "district": record.get("district", ""),
                "state": record.get("state", ""),
                "country": record.get("country", ""),
                "institution_type": record.get(
                    "institution_type", ""
                ),
                "priority": record.get("priority", 2),
            }
        )
        if len(results) >= limit:
            break
    return results
