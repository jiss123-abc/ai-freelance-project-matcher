import ast
import json
from pathlib import Path

import pytest

from app.matching import (
    SkillExtractor,
    build_freelancer_text,
    build_project_text,
    compute_text_similarity,
    extract_skills,
    recommend_open_projects,
    score_match,
)

DATA_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "sample_matching_data.json"
)


def load_sample_data():
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def test_full_match_scores_100():
    text = "Python and SQL reporting project"
    result = score_match(
        ["Python", "SQL"],
        ["Python", "SQL"],
        text,
        text,
    )
    assert result["score"] == 100.0
    assert result["skill_coverage"] == 1.0
    assert result["text_similarity"] == pytest.approx(1.0)
    assert result["matched_skills"] == ["Python", "SQL"]
    assert result["missing_skills"] == []


def test_no_match_scores_0():
    result = score_match(
        ["Python", "SQL"],
        ["Accounting", "Taxation"],
        "Python SQL backend API",
        "Accounting taxation finance",
    )
    assert result["score"] == 0.0
    assert result["skill_coverage"] == 0.0
    assert result["text_similarity"] == 0.0
    assert result["matched_skills"] == []
    assert result["missing_skills"] == ["Python", "SQL"]


def test_partial_match_worked_example_scores_65():
    text = "Python and SQL reporting project"
    result = score_match(
        ["Python", "SQL"],
        ["Python"],
        text,
        text,
    )
    assert result["skill_coverage"] == 0.5
    assert result["text_similarity"] == pytest.approx(1.0)
    # 70% * 0.5 coverage + 30% * 1.0 similarity = 65.
    assert result["score"] == 65.0
    assert result["matched_skills"] == ["Python"]
    assert result["missing_skills"] == ["SQL"]


def test_empty_description_gives_zero_text_similarity_without_error():
    result = score_match(
        ["Python"],
        ["Python"],
        "",
        "Python developer",
    )
    assert result["score"] == 70.0
    assert result["skill_coverage"] == 1.0
    assert result["text_similarity"] == 0.0

    empty = score_match(["Python"], [], "", "")
    assert empty["score"] == 0.0
    assert empty["text_similarity"] == 0.0

    assert compute_text_similarity("", "Python") == 0.0
    assert compute_text_similarity("   ", "   ") == 0.0


def test_project_without_skills_uses_text_similarity_only():
    text = "Python data reporting dashboard"
    result = score_match([], ["Python"], text, text)
    assert result["skill_coverage"] is None
    assert result["text_similarity"] == pytest.approx(1.0)
    assert result["score"] == 100.0
    assert result["matched_skills"] == []
    assert result["missing_skills"] == []

    unrelated = score_match(
        [],
        ["Python"],
        "Python data reporting dashboard",
        "Accounting taxation finance",
    )
    assert unrelated["score"] == 0.0
    assert unrelated["text_similarity"] == 0.0


def test_skill_extraction_handles_symbol_skill_names_exactly():
    extractor = SkillExtractor(
        ["C", "C++", "C#", "Node.js", "Python"]
    )
    assert extractor.extract("C, C++, C# and Node.js") == [
        "C",
        "C++",
        "C#",
        "Node.js",
    ]
    assert extractor.extract("C# and C++") == ["C#", "C++"]
    assert extractor.extract("C only") == ["C"]
    assert extractor.extract("ABC and C++ work") == ["C++"]
    assert extractor.extract("node.JS with PYTHON") == [
        "Node.js",
        "Python",
    ]
    assert extractor.extract("") == []
    assert extractor.extract(None) == []

    only_c = SkillExtractor(["C"])
    assert only_c.extract("C# and C++") == []
    assert only_c.extract("C, C# and C++") == ["C"]


def test_extract_skills_deduplicates_skill_names():
    extractor = SkillExtractor(["Python", "python"])
    assert extractor.extract("PYTHON and python") == ["Python"]
    assert extract_skills("Python SQL", ["Python", "SQL"]) == [
        "Python",
        "SQL",
    ]
    assert extract_skills("Python", []) == []


def test_skill_matching_is_case_insensitive_and_keeps_names_distinct():
    text = "Node.js and C# work"
    result = score_match(
        ["Node.js", "C#"],
        ["node.JS", "c++"],
        text,
        text,
    )
    assert result["skill_coverage"] == 0.5
    assert result["score"] == 65.0
    assert result["matched_skills"] == ["Node.js"]
    assert result["missing_skills"] == ["C#"]


def test_text_helpers_use_only_relevant_profile_fields():
    assert (
        build_project_text(
            {"title": "Data project", "description": "Build reports"}
        )
        == "Data project Build reports"
    )
    assert (
        build_freelancer_text(
            {
                "bio": "Analyst",
                "interests": "Reporting",
                "experience": [
                    {
                        "job_title": "Analyst",
                        "company_name": "Example Co",
                        "description": "Built SQL reports",
                    }
                ],
            }
        )
        == "Analyst Reporting Analyst Example Co Built SQL reports"
    )


def test_recommend_open_projects_filters_and_ranks_sample_data():
    sample = load_sample_data()
    software_freelancer = sample["freelancers"][0]
    results = recommend_open_projects(
        sample["projects"], software_freelancer
    )
    assert results
    assert all(item["status"] == "open" for item in results)
    assert 4 not in {item["project_id"] for item in results}
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    assert results[0]["project_id"] == 1
    assert results[0]["missing_skills"] == []


def test_sample_matching_data_is_labelled_and_spans_multiple_fields():
    sample = load_sample_data()
    assert "sample data" in sample["description"].lower()
    skills = {item["skill_name"] for item in sample["skills"]}
    assert {"C", "C++", "C#", "Node.js"} <= skills
    for field_skill in (
        "Accounting",
        "Patient Care",
        "Structural Engineering",
        "Teaching",
        "Hospitality Management",
    ):
        assert field_skill in skills
    assert sample["projects"]
    assert sample["freelancers"]
    assert any(
        project["status"] == "closed"
        for project in sample["projects"]
    )
    assert any(
        project["status"] == "open"
        for project in sample["projects"]
    )


def test_matching_package_has_no_flask_or_route_imports():
    matching_dir = (
        Path(__file__).resolve().parents[1] / "app" / "matching"
    )
    files = sorted(matching_dir.glob("*.py"))
    assert files
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("flask")
                    assert not alias.name.startswith("app.routes")
                    assert not alias.name.startswith("app.models")
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("flask")
                assert not module.startswith("app.routes")
                assert not module.startswith("app.models")
