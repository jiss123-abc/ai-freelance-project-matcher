import json
from pathlib import Path

from .places import normalize_search, tokenize_search

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"

STARTER_CATEGORIES = {
    "institution": "starter_institutions.json",
    "degree": "starter_degrees.json",
    "field_of_study": "starter_fields.json",
    "job_title": "starter_job_titles.json",
    "company": "starter_companies.json",
}

DEGREE_FIELDS_FILE = "degree_fields.json"

_STARTER_CACHE = {}
_DEGREE_FIELDS_CACHE = {}


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _dedupe_values(raw_values):
    seen = set()
    values = []
    for item in raw_values:
        if not isinstance(item, str):
            continue
        value = item.strip()
        if not value:
            continue
        key = normalize_search(value)
        if key in seen:
            continue
        seen.add(key)
        values.append(value)
    return tuple(values)


def _starter_cache_key(category, data_dir):
    base_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
    return (category, str(base_dir.resolve()))


def load_starter_values(category, data_dir=None):
    filename = STARTER_CATEGORIES.get(category)
    if filename is None:
        return ()

    key = _starter_cache_key(category, data_dir)
    if key in _STARTER_CACHE:
        return _STARTER_CACHE[key]

    base_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
    payload = _load_json(base_dir / filename)
    if isinstance(payload, dict):
        payload = payload.get("values", [])
    if not isinstance(payload, list):
        values = ()
    else:
        values = _dedupe_values(payload)
    _STARTER_CACHE[key] = values
    return values


def _load_degree_fields_mapping(data_dir=None):
    base_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
    key = str(base_dir.resolve())
    cached = _DEGREE_FIELDS_CACHE.get(key)
    if cached is not None:
        return cached

    payload = _load_json(base_dir / DEGREE_FIELDS_FILE)
    normalized = {}
    if isinstance(payload, dict):
        mappings = payload.get("mappings", {})
        if isinstance(mappings, dict):
            for degree, fields in mappings.items():
                if not isinstance(degree, str):
                    continue
                if not isinstance(fields, list):
                    continue
                values = _dedupe_values(fields)
                if values:
                    normalized[normalize_search(degree)] = values
    _DEGREE_FIELDS_CACHE[key] = normalized
    return normalized


def get_degree_fields(degree, data_dir=None):
    if not degree:
        return ()
    mapping = _load_degree_fields_mapping(data_dir)
    return mapping.get(normalize_search(degree.strip()), ())


def field_is_mapped(degree, field_of_study, data_dir=None):
    if not degree or not field_of_study:
        return False
    mapped = get_degree_fields(degree, data_dir)
    if not mapped:
        return False
    field_key = normalize_search(field_of_study.strip())
    return any(
        normalize_search(value) == field_key for value in mapped
    )


def degree_fields_payload(data_dir=None):
    mapping = _load_degree_fields_mapping(data_dir)
    return {
        degree_key: list(fields)
        for degree_key, fields in mapping.items()
    }


def degree_field_mapping_problems(data_dir=None):
    listed_degrees = load_starter_values("degree", data_dir)
    mapping = _load_degree_fields_mapping(data_dir)
    listed_keys = {
        normalize_search(degree.strip()): degree
        for degree in listed_degrees
    }
    missing = sorted(
        degree
        for key, degree in listed_keys.items()
        if not mapping.get(key)
    )
    extra = sorted(key for key in mapping if key not in listed_keys)
    return {"missing": missing, "extra": extra}


def _is_truthy(value):
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {
        "1",
        "true",
        "on",
        "yes",
    }


def validate_degree_field(
    degree,
    field_of_study,
    is_other=False,
    original_degree=None,
    original_field_of_study=None,
    data_dir=None,
):
    degree_text = (degree or "").strip()
    field_text = (field_of_study or "").strip()
    other_selected = _is_truthy(is_other)

    if not field_text:
        if other_selected:
            return (
                "Enter a field of study when choosing "
                "Other (type it)."
            )
        return None

    if original_degree is not None and original_field_of_study is not None:
        if (
            normalize_search(degree_text)
            == normalize_search((original_degree or "").strip())
            and normalize_search(field_text)
            == normalize_search(
                (original_field_of_study or "").strip()
            )
        ):
            return None

    if not degree_text:
        return "Choose a degree before entering a field of study."

    mapped_fields = get_degree_fields(degree_text, data_dir)
    if not mapped_fields:
        return None

    if other_selected:
        return None

    field_key = normalize_search(field_text)
    allowed_keys = {
        normalize_search(value) for value in mapped_fields
    }
    if field_key in allowed_keys:
        return None
    return (
        f"Field of study must be one of the fields listed for "
        f"{degree_text}, or choose 'Other (type it)'."
    )


def _prefix_match(value, terms):
    tokens = tokenize_search(value)
    return all(
        any(token.startswith(term) for token in tokens)
        for term in terms
    )


def _starts_with_query(value, raw_query):
    query_key = normalize_search(" ".join(raw_query.split()))
    value_key = normalize_search(" ".join(str(value).split()))
    return bool(query_key) and value_key.startswith(query_key)


def search_starter(
    category,
    query,
    data_dir=None,
    limit=10,
    degree=None,
    allow_empty=False,
):
    raw_query = (query or "").strip()
    min_query_length = (
        1 if category in {"job_title", "company"} else 2
    )
    if not raw_query:
        if not allow_empty:
            return []
        terms = ()
    else:
        if len(raw_query) < min_query_length and not allow_empty:
            return []
        terms = tokenize_search(raw_query)
        if not terms and not allow_empty:
            return []

    if limit <= 0:
        return []

    if category == "field_of_study":
        if not degree:
            return []
        values = get_degree_fields(degree, data_dir)
    else:
        values = load_starter_values(category, data_dir)
    if not values:
        return []

    if not terms:
        return list(values[:limit])

    prefix_results = []
    other_results = []
    for value in values:
        if not _prefix_match(value, terms):
            continue
        if _starts_with_query(value, raw_query):
            prefix_results.append(value)
        else:
            other_results.append(value)
    return (prefix_results + other_results)[:limit]
