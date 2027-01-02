from functools import lru_cache

import spacy
from spacy.matcher import PhraseMatcher


def normalize_skill_name(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split()).casefold()


def _clean_skill_name(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


class SkillExtractor:
    """Extract known skills from text using spaCy's blank English tokenizer."""

    def __init__(self, skill_names=()):
        self._nlp = spacy.blank("en")
        self._matcher = PhraseMatcher(self._nlp.vocab, attr="LOWER")
        self._canonical = {}

        seen = set()
        for raw_name in skill_names or ():
            display_name = _clean_skill_name(raw_name)
            if not display_name:
                continue
            normalized = normalize_skill_name(display_name)
            if normalized in seen:
                continue
            seen.add(normalized)
            pattern_doc = self._nlp.make_doc(display_name.lower())
            if len(pattern_doc) == 0:
                continue
            match_key = f"skill_{len(self._canonical)}"
            self._canonical[match_key] = display_name
            self._matcher.add(match_key, [pattern_doc])

    @staticmethod
    def _valid_boundary(text, doc, start, end):
        if start >= end:
            return False
        start_char = doc[start].idx
        end_char = doc[end - 1].idx + len(doc[end - 1].text)
        before = text[start_char - 1] if start_char > 0 else ""
        after = text[end_char] if end_char < len(text) else ""
        # "C#" is tokenized as "C" followed by "#". Do not report "C"
        # when the symbol is part of a longer punctuation-based skill.
        if (after and after in "#+") or (
            before and before in "#+"
        ):
            return False
        return True

    def extract(self, text):
        if not isinstance(text, str) or not text.strip():
            return []
        if not self._canonical:
            return []

        normalized_text = text.lower()
        doc = self._nlp.make_doc(normalized_text)
        raw_matches = self._matcher(doc)
        if not raw_matches:
            return []

        candidates = []
        for match_id, start, end in raw_matches:
            match_key = self._nlp.vocab.strings[match_id]
            name = self._canonical.get(match_key)
            if name is None:
                continue
            if not self._valid_boundary(
                normalized_text, doc, start, end
            ):
                continue
            candidates.append((start, end, name))

        # Prefer longer phrases when matches overlap, then return text order.
        candidates.sort(key=lambda item: (-(item[1] - item[0]), item[0]))
        selected = []
        for start, end, name in candidates:
            overlaps = any(
                not (end <= selected_start or start >= selected_end)
                for selected_start, selected_end, _ in selected
            )
            if not overlaps:
                selected.append((start, end, name))
        selected.sort(key=lambda item: item[0])

        results = []
        seen = set()
        for _, _, name in selected:
            normalized = normalize_skill_name(name)
            if normalized not in seen:
                seen.add(normalized)
                results.append(name)
        return results


@lru_cache(maxsize=32)
def _cached_extractor(skill_names):
    return SkillExtractor(skill_names)


def extract_skills(text, skill_names):
    cleaned = tuple(
        _clean_skill_name(name)
        for name in skill_names or ()
        if _clean_skill_name(name)
    )
    if not cleaned:
        return []
    return _cached_extractor(cleaned).extract(text)
