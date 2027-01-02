from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .skills import normalize_skill_name

SKILL_WEIGHT = 0.70
TEXT_WEIGHT = 0.30


def _clean_text(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()


def _flatten_text(value):
    if value is None:
        return []
    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []
    if isinstance(value, dict):
        parts = []
        for key in ("job_title", "company_name", "description"):
            parts.extend(_flatten_text(value.get(key)))
        return parts
    if isinstance(value, (list, tuple, set)):
        parts = []
        for item in value:
            parts.extend(_flatten_text(item))
        return parts
    cleaned = str(value).strip()
    return [cleaned] if cleaned else []


def build_project_text(project):
    if isinstance(project, str):
        return _clean_text(project)
    if not isinstance(project, dict):
        return ""
    parts = [
        _clean_text(project.get("title")),
        _clean_text(project.get("description")),
    ]
    return " ".join(part for part in parts if part)


def build_freelancer_text(freelancer):
    if isinstance(freelancer, str):
        return _clean_text(freelancer)
    if not isinstance(freelancer, dict):
        return ""
    parts = []
    parts.extend(_flatten_text(freelancer.get("bio")))
    parts.extend(_flatten_text(freelancer.get("interests")))
    parts.extend(_flatten_text(freelancer.get("experience")))
    return " ".join(part for part in parts if part)


def compute_text_similarity(project_text, freelancer_text):
    left = _clean_text(project_text)
    right = _clean_text(freelancer_text)
    if not left or not right:
        return 0.0
    try:
        vectorizer = TfidfVectorizer()
        matrix = vectorizer.fit_transform([left, right])
    except ValueError:
        return 0.0
    if matrix.shape[1] == 0:
        return 0.0
    similarity = float(
        cosine_similarity(matrix[0:1], matrix[1:2])[0][0]
    )
    if similarity != similarity:
        return 0.0
    return max(0.0, min(1.0, similarity))


def _normalize_skills(skill_names):
    if skill_names is None:
        return []
    if isinstance(skill_names, str):
        skill_names = [skill_names]
    cleaned = []
    seen = set()
    for raw_name in skill_names:
        if not isinstance(raw_name, str):
            continue
        display = " ".join(raw_name.split())
        normalized = normalize_skill_name(display)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(display)
    return cleaned


def score_match(
    project_skills,
    freelancer_skills,
    project_text="",
    freelancer_text="",
):
    project_list = _normalize_skills(project_skills)
    freelancer_list = _normalize_skills(freelancer_skills)
    freelancer_keys = {
        normalize_skill_name(name) for name in freelancer_list
    }

    matched_skills = []
    missing_skills = []
    for skill_name in project_list:
        if normalize_skill_name(skill_name) in freelancer_keys:
            matched_skills.append(skill_name)
        else:
            missing_skills.append(skill_name)

    similarity = compute_text_similarity(
        project_text, freelancer_text
    )

    if project_list:
        skill_coverage = len(matched_skills) / len(project_list)
        raw_score = (
            SKILL_WEIGHT * skill_coverage
            + TEXT_WEIGHT * similarity
        ) * 100.0
    else:
        skill_coverage = None
        raw_score = similarity * 100.0

    score = round(max(0.0, min(100.0, raw_score)), 2)
    return {
        "score": score,
        "skill_coverage": skill_coverage,
        "text_similarity": round(similarity, 6),
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
    }


def recommend_open_projects(projects, freelancer):
    freelancer_skills = []
    freelancer_text = ""
    if isinstance(freelancer, dict):
        freelancer_skills = freelancer.get("skills", [])
        freelancer_text = build_freelancer_text(freelancer)

    ranked = []
    for index, project in enumerate(projects or ()):
        if not isinstance(project, dict):
            continue
        status = str(project.get("status") or "").strip().casefold()
        if status != "open":
            continue
        result = score_match(
            project.get("skills", []),
            freelancer_skills,
            build_project_text(project),
            freelancer_text,
        )
        ranked.append(
            (
                result,
                {
                    "project_id": project.get(
                        "project_id", project.get("id")
                    ),
                    "title": project.get("title", ""),
                    "status": project.get("status", ""),
                },
                index,
            )
        )

    ranked.sort(key=lambda item: (-item[0]["score"], item[2]))
    results = []
    for result, project_details, _ in ranked:
        combined = dict(project_details)
        combined.update(result)
        results.append(combined)
    return results
