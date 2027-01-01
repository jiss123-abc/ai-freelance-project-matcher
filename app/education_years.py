import json
from datetime import date
from pathlib import Path

from .places import tokenize_search

DEFAULT_DURATIONS_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "degree_durations.json"
)
FIRST_EDUCATION_YEAR = 1960
DEFAULT_MIN_YEARS = 0
DEFAULT_MAX_YEARS = 10

_DURATION_CACHE = {}


def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalise_entry(entry):
    if not isinstance(entry, dict):
        return []
    names = entry.get("names")
    if not isinstance(names, list):
        return []
    names = [
        str(name).strip()
        for name in names
        if isinstance(name, str) and name.strip()
    ]
    if not names:
        return []
    typical = _safe_int(entry.get("typical_years"), None)
    minimum = _safe_int(entry.get("min_years"), DEFAULT_MIN_YEARS)
    maximum = _safe_int(entry.get("max_years"), DEFAULT_MAX_YEARS)
    if typical is None or minimum < 0 or maximum < minimum:
        return []
    if typical < minimum or typical > maximum:
        return []
    label = " / ".join(names)
    rules = []
    for name in names:
        tokens = tokenize_search(name)
        if not tokens:
            continue
        rules.append(
            {
                "tokens": tokens,
                "typical_years": typical,
                "min_years": minimum,
                "max_years": maximum,
                "label": label,
            }
        )
    return rules


def _load_duration_data(path=None):
    path = Path(path) if path is not None else DEFAULT_DURATIONS_PATH
    key = str(path.resolve())
    cached = _DURATION_CACHE.get(key)
    if cached is not None:
        return cached

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    default_payload = payload.get("default")
    if not isinstance(default_payload, dict):
        default_payload = {}
    default_rule = {
        "min_years": _safe_int(
            default_payload.get("min_years"), DEFAULT_MIN_YEARS
        ),
        "max_years": _safe_int(
            default_payload.get("max_years"), DEFAULT_MAX_YEARS
        ),
    }
    if default_rule["min_years"] < 0:
        default_rule["min_years"] = DEFAULT_MIN_YEARS
    if default_rule["max_years"] < default_rule["min_years"]:
        default_rule["max_years"] = default_rule["min_years"]

    rules = []
    entries = payload.get("degrees")
    if isinstance(entries, list):
        for entry in entries:
            rules.extend(_normalise_entry(entry))
    rules.sort(key=lambda rule: (-len(rule["tokens"]), rule["tokens"]))

    js_payload = {
        "default": dict(default_rule),
        "rules": [
            {
                "tokens": list(rule["tokens"]),
                "typical_years": rule["typical_years"],
                "min_years": rule["min_years"],
                "max_years": rule["max_years"],
                "label": rule["label"],
            }
            for rule in rules
        ],
    }
    data = {
        "default": default_rule,
        "rules": tuple(rules),
        "payload": js_payload,
    }
    _DURATION_CACHE[key] = data
    return data


def get_degree_duration(degree, path=None):
    data = _load_duration_data(path)
    tokens = tokenize_search(degree or "")
    for rule in data["rules"]:
        prefix = rule["tokens"]
        if len(tokens) >= len(prefix) and tokens[: len(prefix)] == prefix:
            return {
                "known": True,
                "label": rule["label"],
                "typical_years": rule["typical_years"],
                "min_years": rule["min_years"],
                "max_years": rule["max_years"],
            }
    default = data["default"]
    return {
        "known": False,
        "label": "",
        "typical_years": None,
        "min_years": default["min_years"],
        "max_years": default["max_years"],
    }


def degree_duration_payload(path=None):
    return _load_duration_data(path)["payload"]


def _is_blank(value):
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def _parse_year(value):
    if _is_blank(value):
        return None, False
    try:
        return int(str(value).strip()), False
    except (TypeError, ValueError):
        return None, True


def validate_education_years(
    degree,
    start_year,
    end_year,
    today=None,
    path=None,
):
    current_year = (today or date.today()).year
    errors = {"start_year": [], "end_year": []}
    start, start_invalid = _parse_year(start_year)
    end, end_invalid = _parse_year(end_year)
    start_has_error = False

    if start_invalid:
        errors["start_year"].append("Enter a valid start year.")
        start_has_error = True
    elif start is not None:
        if start < FIRST_EDUCATION_YEAR:
            errors["start_year"].append(
                f"Start year must be {FIRST_EDUCATION_YEAR} or later."
            )
            start_has_error = True
        elif start > current_year:
            errors["start_year"].append(
                "Start year cannot be in the future "
                f"(latest is {current_year})."
            )
            start_has_error = True

    if end_invalid:
        errors["end_year"].append("Enter a valid end year.")
    elif end is not None:
        if _is_blank(start_year):
            errors["end_year"].append(
                "Start year is required when an end year is entered."
            )
        elif not start_has_error and start is not None:
            if end > current_year:
                errors["end_year"].append(
                    "A completed course cannot end after "
                    f"{current_year}. Choose Present / pursuing if "
                    "the course is not finished."
                )
            elif end < start:
                errors["end_year"].append(
                    "End year cannot be before start year."
                )
            else:
                rule = get_degree_duration(degree, path=path)
                duration = end - start
                minimum = rule["min_years"]
                maximum = rule["max_years"]
                if duration < minimum or duration > maximum:
                    earliest = start + minimum
                    latest = start + maximum
                    if rule["known"]:
                        errors["end_year"].append(
                            f"{rule['label']} duration must be between "
                            f"{minimum} and {maximum} years (end year "
                            f"between {earliest} and {latest}; typical "
                            f"{rule['typical_years']} years)."
                        )
                    else:
                        errors["end_year"].append(
                            "For an unknown degree, the course duration "
                            f"must be between {minimum} and {maximum} "
                            f"years (end year between {earliest} and "
                            f"{latest})."
                        )
    return errors
