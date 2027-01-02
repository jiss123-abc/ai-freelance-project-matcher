import pandas as pd
import pytest

from app.analytics.calculations import (
    calculate_acceptance_summary,
    calculate_applications_per_project,
    calculate_match_score_by_status,
    calculate_missing_skills,
    calculate_skill_demand,
)
from app.analytics.exports import sanitize_csv_value


def make_frame(columns, rows=()):
    return pd.DataFrame(rows, columns=columns)


def test_skill_demand_counts_all_and_open_projects():
    skills = make_frame(
        ["skill_id", "skill_name", "skill_type"],
        [
            (1, "Python", "language"),
            (2, "SQL", "database"),
            (3, "Rust", "language"),
        ],
    )
    project_skills = make_frame(
        [
            "project_id",
            "skill_id",
            "skill_name",
            "project_status",
        ],
        [
            (1, 1, "Python", "open"),
            (2, 1, "Python", "closed"),
            (1, 2, "SQL", " Open "),
        ],
    )

    result = calculate_skill_demand(skills, project_skills)

    assert result.to_dict("records") == [
        {
            "skill_id": 1,
            "skill_name": "Python",
            "skill_type": "language",
            "project_count": 2,
            "open_project_count": 1,
        },
        {
            "skill_id": 2,
            "skill_name": "SQL",
            "skill_type": "database",
            "project_count": 1,
            "open_project_count": 1,
        },
        {
            "skill_id": 3,
            "skill_name": "Rust",
            "skill_type": "language",
            "project_count": 0,
            "open_project_count": 0,
        },
    ]


def test_skill_demand_handles_empty_inputs():
    empty_skills = make_frame(
        ["skill_id", "skill_name", "skill_type"]
    )
    empty_project_skills = make_frame(
        [
            "project_id",
            "skill_id",
            "skill_name",
            "project_status",
        ]
    )

    assert calculate_skill_demand(
        empty_skills, empty_project_skills
    ).empty

    skills = make_frame(
        ["skill_id", "skill_name", "skill_type"],
        [(1, "Python", "language")],
    )
    result = calculate_skill_demand(skills, empty_project_skills)
    assert result.loc[0, "project_count"] == 0
    assert result.loc[0, "open_project_count"] == 0


def test_missing_skills_counts_project_skills_not_owned_by_applicant():
    applications = make_frame(
        ["application_id", "profile_id", "project_id"],
        [
            (1, 10, 1),
            (2, 11, 1),
            (3, 12, 1),
        ],
    )
    project_skills = make_frame(
        ["project_id", "skill_id", "skill_name"],
        [
            (1, 1, "Python"),
            (1, 2, "SQL"),
        ],
    )
    freelancer_skills = make_frame(
        ["profile_id", "skill_id"],
        [
            (10, 1),
            (12, 1),
            (12, 2),
        ],
    )

    result = calculate_missing_skills(
        applications, project_skills, freelancer_skills
    )

    assert result.to_dict("records") == [
        {
            "skill_id": 2,
            "skill_name": "SQL",
            "missing_application_count": 2,
        },
        {
            "skill_id": 1,
            "skill_name": "Python",
            "missing_application_count": 1,
        },
    ]


def test_missing_skills_is_empty_when_no_applications_or_no_gaps():
    applications = make_frame(
        ["application_id", "profile_id", "project_id"],
        [(1, 10, 1)],
    )
    project_skills = make_frame(
        ["project_id", "skill_id", "skill_name"],
        [(1, 1, "Python")],
    )
    freelancer_skills = make_frame(
        ["profile_id", "skill_id"],
        [(10, 1)],
    )
    assert calculate_missing_skills(
        applications, project_skills, freelancer_skills
    ).empty

    empty_apps = make_frame(
        ["application_id", "profile_id", "project_id"]
    )
    assert calculate_missing_skills(
        empty_apps, project_skills, freelancer_skills
    ).empty


def test_applications_per_project_includes_projects_with_zero_applications():
    projects = make_frame(
        ["project_id", "title", "status"],
        [
            (1, "Alpha", "open"),
            (2, "Beta", "closed"),
            (3, "Gamma", "open"),
        ],
    )
    applications = make_frame(
        ["application_id", "project_id"],
        [
            (1, 1),
            (2, 1),
            (3, 2),
        ],
    )

    result = calculate_applications_per_project(
        projects, applications
    )

    assert result.to_dict("records") == [
        {
            "project_id": 1,
            "project_title": "Alpha",
            "project_status": "open",
            "application_count": 2,
        },
        {
            "project_id": 2,
            "project_title": "Beta",
            "project_status": "closed",
            "application_count": 1,
        },
        {
            "project_id": 3,
            "project_title": "Gamma",
            "project_status": "open",
            "application_count": 0,
        },
    ]


def test_applications_per_project_handles_empty_inputs():
    empty_projects = make_frame(
        ["project_id", "title", "status"]
    )
    empty_apps = make_frame(["application_id", "project_id"])
    assert calculate_applications_per_project(
        empty_projects, empty_apps
    ).empty


def test_acceptance_rate_excludes_pending_and_is_no_data_without_decisions():
    applications = make_frame(
        ["application_id", "status"],
        [
            (1, "Accepted"),
            (2, " accepted "),
            (3, "rejected"),
            (4, "pending"),
            (5, "pending"),
        ],
    )

    summary = calculate_acceptance_summary(applications)
    assert summary["accepted"] == 2
    assert summary["rejected"] == 1
    assert summary["pending"] == 2
    assert summary["decided"] == 3
    assert summary["acceptance_rate"] == pytest.approx(2 / 3)

    only_pending = make_frame(
        ["application_id", "status"],
        [(1, "pending")],
    )
    pending_summary = calculate_acceptance_summary(only_pending)
    assert pending_summary["accepted"] == 0
    assert pending_summary["rejected"] == 0
    assert pending_summary["pending"] == 1
    assert pending_summary["decided"] == 0
    assert pending_summary["acceptance_rate"] is None

    empty_summary = calculate_acceptance_summary(
        make_frame(["application_id", "status"])
    )
    assert empty_summary["acceptance_rate"] is None
    assert empty_summary["decided"] == 0


def test_match_score_by_status_averages_saved_scores_and_ignores_nulls():
    applications = make_frame(
        ["application_id", "status", "match_score"],
        [
            (1, "accepted", 80.0),
            (2, " Accepted ", 90.0),
            (3, "accepted", None),
            (4, "rejected", 50.0),
            (5, "pending", 70.0),
            (6, "pending", 65.0),
        ],
    )

    result = calculate_match_score_by_status(applications)

    assert result.to_dict("records") == [
        {
            "status": "accepted",
            "application_count": 3,
            "scored_application_count": 2,
            "average_match_score": 85.0,
        },
        {
            "status": "rejected",
            "application_count": 1,
            "scored_application_count": 1,
            "average_match_score": 50.0,
        },
        {
            "status": "pending",
            "application_count": 2,
            "scored_application_count": 2,
            "average_match_score": 67.5,
        },
    ]

    empty = calculate_match_score_by_status(
        make_frame(["application_id", "status", "match_score"])
    )
    assert empty.empty

    no_scores = calculate_match_score_by_status(
        make_frame(
            ["application_id", "status", "match_score"],
            [(1, "accepted", None), (2, "rejected", None)],
        )
    )
    assert no_scores.empty


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+SUM(A1:A2)",
        "-2+3",
        "@SUM(A1:A2)",
        "\t=1+1",
        "\r=1+1",
        "  =1+1",
    ],
)
def test_csv_formula_cells_are_neutralized(value):
    assert sanitize_csv_value(value) == "'" + value


def test_csv_sanitizer_leaves_safe_strings_and_numbers_unchanged():
    assert sanitize_csv_value("Python") == "Python"
    assert sanitize_csv_value("") == ""
    assert sanitize_csv_value(42) == 42
    assert sanitize_csv_value(-42) == -42
    assert sanitize_csv_value(None) is None
