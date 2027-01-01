import json
import pickle
import re
import unicodedata
from array import array
from functools import lru_cache
from pathlib import Path

DEFAULT_PLACES_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "geonames" / "places.json"
)

_TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
_INDEX_CACHE_VERSION = 1


def _parse_code_names(text):
    mapping = {}
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            mapping[parts[0].strip()] = parts[1].strip()
    return mapping


def parse_admin1(text):
    return _parse_code_names(text)


def parse_admin2(text):
    return _parse_code_names(text)


def parse_countries(text):
    mapping = {}
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 5:
            mapping[parts[0].strip()] = parts[4].strip()
    return mapping


def _parse_population(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _collect_places(
    entries,
    cities_text,
    admin1_names,
    admin2_names,
    country_names,
    skip_country=None,
):
    for raw_line in (cities_text or "").splitlines():
        parts = raw_line.rstrip("\r\n").split("\t")
        if len(parts) < 15:
            continue
        if parts[6].strip() != "P":
            continue

        city = parts[1].strip() or parts[2].strip()
        if not city:
            continue

        country_code = parts[8].strip()
        if skip_country and country_code == skip_country:
            continue

        admin1_code = parts[10].strip()
        admin2_code = parts[11].strip()
        population = _parse_population(parts[14])

        admin1_key = (
            f"{country_code}.{admin1_code}" if admin1_code else ""
        )
        state = admin1_names.get(admin1_key, "")

        district = ""
        if admin1_code and admin2_code:
            admin2_key = (
                f"{country_code}.{admin1_code}.{admin2_code}"
            )
            district = admin2_names.get(admin2_key, "")

        country = country_names.get(country_code, country_code)

        if country_code == "IN":
            if state.casefold() == "kerala":
                priority = 0
            else:
                priority = 1
        else:
            priority = 2

        label_parts = [
            part for part in (city, district, state, country) if part
        ]
        if not label_parts:
            continue

        label = ", ".join(label_parts)
        previous = entries.get(label)
        if previous is None or (
            priority < previous[0]
            or (priority == previous[0] and population > previous[1])
        ):
            entries[label] = (priority, population)


def build_place_index(
    cities_text,
    admin1_text,
    countries_text,
    india_text="",
    admin2_text="",
):
    """Build sorted 'Place, District, State, Country' labels."""
    admin1_names = parse_admin1(admin1_text)
    admin2_names = parse_admin2(admin2_text)
    country_names = parse_countries(countries_text)

    entries = {}
    _collect_places(
        entries,
        india_text,
        admin1_names,
        admin2_names,
        country_names,
    )
    _collect_places(
        entries,
        cities_text,
        admin1_names,
        admin2_names,
        country_names,
        skip_country="IN",
    )

    ordered = sorted(
        entries.items(),
        key=lambda item: (
            item[1][0],
            -item[1][1],
            item[0].casefold(),
        ),
    )
    return [label for label, _ in ordered]


def count_place_groups(labels):
    total = len(labels)
    india = sum(1 for label in labels if label.endswith(", India"))
    kerala = sum(1 for label in labels if ", Kerala, India" in label)
    return {
        "total": total,
        "kerala": kerala,
        "india": india,
        "outside_india": total - india,
    }


def normalize_search(text):
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return stripped.casefold()


def tokenize_search(text):
    return tuple(_TOKEN_PATTERN.findall(normalize_search(text)))


def _matches_prefix_terms(tokens, terms):
    return all(
        any(token.startswith(term) for token in tokens)
        for term in terms
    )


class PlacesIndex:
    __slots__ = ("labels", "search_texts", "prefix_buckets")

    def __init__(
        self, labels, search_texts=None, prefix_buckets=None
    ):
        if search_texts is not None and prefix_buckets is not None:
            self.labels = tuple(labels)
            self.search_texts = tuple(search_texts)
            self.prefix_buckets = prefix_buckets
            return

        cleaned = tuple(
            label
            for label in labels
            if isinstance(label, str) and label.strip()
        )
        self.labels = cleaned
        search_texts = []
        prefix_buckets = {}

        for index, label in enumerate(cleaned):
            tokens = tokenize_search(label)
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


def index_cache_path(labels_path):
    labels_path = Path(labels_path)
    return labels_path.with_name(
        labels_path.stem + "_index" + labels_path.suffix + ".pkl"
    )


def save_places_index(index, cache_path):
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = cache_path.with_name(cache_path.name + ".tmp")
    payload = (
        _INDEX_CACHE_VERSION,
        index.labels,
        index.search_texts,
        index.prefix_buckets,
    )
    with temporary_path.open("wb") as handle:
        pickle.dump(
            payload, handle, protocol=pickle.HIGHEST_PROTOCOL
        )
    temporary_path.replace(cache_path)


def _load_prebuilt_index(labels_path):
    cache_path = index_cache_path(labels_path)
    try:
        if (
            cache_path.stat().st_mtime_ns
            < Path(labels_path).stat().st_mtime_ns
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
    version, labels, search_texts, prefix_buckets = payload
    if version != _INDEX_CACHE_VERSION:
        return None
    if not isinstance(search_texts, (list, tuple)):
        return None
    if not isinstance(prefix_buckets, dict):
        return None
    if len(labels) != len(search_texts):
        return None
    return PlacesIndex(labels, search_texts, prefix_buckets)


@lru_cache(maxsize=8)
def _load_places_json(path_text):
    try:
        payload = json.loads(
            Path(path_text).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return ()

    if isinstance(payload, dict):
        payload = payload.get("places", [])
    if not isinstance(payload, list):
        return ()

    return tuple(
        item for item in payload if isinstance(item, str) and item.strip()
    )


_PLACES_LABEL_CACHE = {}
_PLACES_INDEX_CACHE = {}


def load_places(path=None):
    path = Path(path) if path is not None else DEFAULT_PLACES_PATH
    key = str(path.resolve())
    labels = _PLACES_LABEL_CACHE.get(key)
    if labels is None:
        labels = _load_places_json(key)
        _PLACES_LABEL_CACHE[key] = labels
    return labels


def load_places_index(path=None):
    path = Path(path) if path is not None else DEFAULT_PLACES_PATH
    key = str(path.resolve())
    index = _PLACES_INDEX_CACHE.get(key)
    if index is None:
        index = _load_prebuilt_index(key)
        if index is None:
            index = PlacesIndex(_load_places_json(key))
        _PLACES_INDEX_CACHE[key] = index
    return index


def search_places(labels, query, limit=10):
    terms = tokenize_search((query or "").strip())
    if not terms or limit <= 0:
        return []

    if isinstance(labels, PlacesIndex):
        index = labels
        candidate_lists = []
        for term in terms:
            if len(term) < 2:
                candidate_lists.append(range(len(index.labels)))
                continue
            bucket = index.prefix_buckets.get(term[:2])
            if not bucket:
                return []
            candidate_lists.append(bucket)
        candidates = min(candidate_lists, key=len)
        results = []
        for item_index in candidates:
            tokens = index.search_texts[item_index].split()
            if _matches_prefix_terms(tokens, terms):
                results.append(index.labels[item_index])
                if len(results) >= limit:
                    break
        return results

    results = []
    for label in labels:
        if _matches_prefix_terms(tokenize_search(label), terms):
            results.append(label)
            if len(results) >= limit:
                break
    return results
