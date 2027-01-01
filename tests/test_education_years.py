import json
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.education_years import (
    degree_duration_payload,
    get_degree_duration,
    validate_education_years,
)
from app.extensions import db
from app.models import Education, FreelancerProfile


def assert_years_valid(degree, start_year, end_year, today):
    errors = validate_education_years(
        degree, start_year, end_year, today=today
    )
    assert not errors["start_year"], errors
    assert not errors["end_year"], errors


@pytest.mark.parametrize(
    "degree,typical,minimum,maximum",
    [
        ("B.Tech", 4, 3, 8),
        ("B.E.", 4, 3, 8),
        ("b.tech", 4, 3, 8),
        ("BCA", 3, 3, 6),
        ("B.Sc", 3, 3, 6),
        ("B.Sc.", 3, 3, 6),
        ("B.A", 3, 3, 6),
        ("B.Com", 3, 3, 6),
        ("BBA", 3, 3, 6),
        ("M.Tech", 2, 1, 4),
        ("M.Sc", 2, 1, 4),
        ("M.A", 2, 1, 4),
        ("M.Com", 2, 1, 4),
        ("MCA", 2, 1, 4),
        ("MBA", 2, 1, 4),
        ("MBBS", 6, 5, 10),
        ("B.Arch", 5, 5, 8),
        ("Diploma", 3, 1, 5),
        ("PhD", 4, 2, 8),
        ("Ph.D.", 4, 2, 8),
    ],
)
def test_degree_duration_starting_values(
    degree, typical, minimum, maximum
):
    rule = get_degree_duration(degree)
    assert rule["known"] is True
    assert rule["typical_years"] == typical
    assert rule["min_years"] == minimum
    assert rule["max_years"] == maximum


def test_degree_duration_matches_composites_and_unknown_degrees():
    composite = get_degree_duration("B.Tech Agricultural Engineering")
    assert composite["known"] is True
    assert composite["label"] == "B.Tech / B.E."
    assert composite["typical_years"] == 4
    assert composite["min_years"] == 3
    assert composite["max_years"] == 8

    nursing = get_degree_duration("B.Sc Nursing")
    assert nursing["known"] is True
    assert nursing["typical_years"] == 3
    assert nursing["min_years"] == 3
    assert nursing["max_years"] == 6

    arts = get_degree_duration("B.A. English")
    assert arts["known"] is True
    assert arts["typical_years"] == 3

    unknown = get_degree_duration("B.F.A.")
    assert unknown["known"] is False
    assert unknown["typical_years"] is None
    assert unknown["min_years"] == 0
    assert unknown["max_years"] == 10


def test_degree_duration_data_is_complete_and_valid():
    payload = degree_duration_payload()
    assert payload["default"] == {"min_years": 0, "max_years": 10}
    assert payload["rules"]
    for rule in payload["rules"]:
        assert rule["tokens"]
        assert rule["min_years"] <= rule["typical_years"]
        assert rule["typical_years"] <= rule["max_years"]


def test_validate_years_accepts_typical_and_lateral_btech():
    today = date(2027, 1, 1)
    assert_years_valid("B.Tech", 2020, 2024, today)
    # Lateral-entry B.Tech: 3 years instead of the typical 4.
    assert_years_valid("B.Tech", 2021, 2024, today)
    assert_years_valid("MBBS", 2020, 2026, today)
    assert_years_valid("MBBS", 2020, 2025, today)
    assert_years_valid("B.Arch", 2022, 2027, today)
    assert_years_valid("Diploma", 2026, 2027, today)
    assert_years_valid("PhD", 2023, 2027, today)


def test_validate_years_rejects_out_of_range_known_degrees():
    today = date(2027, 1, 1)
    cases = [
        (
            "B.Tech",
            2021,
            2023,
            "B.Tech / B.E. duration must be between 3 and 8 years",
        ),
        (
            "B.Tech",
            2017,
            2026,
            "B.Tech / B.E. duration must be between 3 and 8 years",
        ),
        (
            "MBBS",
            2020,
            2024,
            "MBBS duration must be between 5 and 10 years",
        ),
        (
            "B.Arch",
            2023,
            2027,
            "B.Arch duration must be between 5 and 8 years",
        ),
        (
            "Diploma",
            2021,
            2027,
            "Diploma duration must be between 1 and 5 years",
        ),
        (
            "PhD",
            2026,
            2027,
            "PhD / Ph.D. duration must be between 2 and 8 years",
        ),
    ]
    for degree, start, end, expected in cases:
        errors = validate_education_years(
            degree, start, end, today=today
        )
        assert not errors["start_year"]
        assert errors["end_year"]
        assert expected in errors["end_year"][0]


def test_validate_years_unknown_degree_allows_zero_to_ten_years():
    today = date(2027, 1, 1)
    assert_years_valid("Custom Degree", 2024, 2024, today)
    assert_years_valid("Custom Degree", 2017, 2027, today)
    errors = validate_education_years(
        "Custom Degree", 2016, 2027, today=today
    )
    assert errors["end_year"] == [
        "For an unknown degree, the course duration must be between "
        "0 and 10 years (end year between 2016 and 2026)."
    ]
    before = validate_education_years(
        "Custom Degree", 2024, 2023, today=today
    )
    assert before["end_year"] == [
        "End year cannot be before start year."
    ]


def test_validate_years_boundaries_and_required_messages():
    today = date(2027, 1, 1)
    future_start = validate_education_years(
        "B.Tech", 2028, "", today=today
    )
    assert future_start["start_year"] == [
        "Start year cannot be in the future (latest is 2027)."
    ]

    old_start = validate_education_years(
        "B.Tech", 1959, "", today=today
    )
    assert old_start["start_year"] == [
        "Start year must be 1960 or later."
    ]

    future_end = validate_education_years(
        "B.Tech", 2024, 2028, today=today
    )
    assert future_end["end_year"] == [
        "A completed course cannot end after 2027. "
        "Choose Present / pursuing if the course is not finished."
    ]

    missing_start = validate_education_years(
        "B.Tech", "", 2025, today=today
    )
    assert missing_start["end_year"] == [
        "Start year is required when an end year is entered."
    ]

    invalid_start = validate_education_years(
        "B.Tech", "abc", "", today=today
    )
    assert invalid_start["start_year"] == ["Enter a valid start year."]

    invalid_end = validate_education_years(
        "B.Tech", 2020, "xyz", today=today
    )
    assert invalid_end["end_year"] == ["Enter a valid end year."]

    pursuing = validate_education_years(
        "B.Tech", 2027, "", today=today
    )
    assert not pursuing["start_year"]
    assert not pursuing["end_year"]


def test_education_form_embeds_duration_rules_and_current_year(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    today = date.today()
    html = client.get("/profile/education/new").get_data(
        as_text=True
    )
    assert f'data-current-year="{today.year}"' in html
    match = re.search(
        r'<script[^>]*id="degree-duration-data"[^>]*>(.*?)</script>',
        html,
        re.S,
    )
    assert match is not None
    payload = json.loads(match.group(1))
    assert payload["default"] == {"min_years": 0, "max_years": 10}
    btech = next(
        rule
        for rule in payload["rules"]
        if rule["tokens"] == ["b", "tech"]
    )
    assert btech["typical_years"] == 4
    assert btech["min_years"] == 3
    assert btech["max_years"] == 8
    assert btech["label"] == "B.Tech / B.E."


def test_lateral_entry_btech_three_years_is_accepted(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "B.Tech",
            "start_year": str(current - 3),
            "end_year": str(current),
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.scalar(select(Education))
        assert education is not None
        assert education.start_year == current - 3
        assert education.end_year == current
        assert education.end_year - education.start_year == 3


@pytest.mark.parametrize(
    "degree,duration,expected",
    [
        (
            "B.Tech",
            2,
            "B.Tech / B.E. duration must be between 3 and 8 years",
        ),
        (
            "B.Tech",
            9,
            "B.Tech / B.E. duration must be between 3 and 8 years",
        ),
        (
            "MBBS",
            4,
            "MBBS duration must be between 5 and 10 years",
        ),
        (
            "B.Arch",
            4,
            "B.Arch duration must be between 5 and 8 years",
        ),
        (
            "Diploma",
            6,
            "Diploma duration must be between 1 and 5 years",
        ),
        (
            "PhD",
            1,
            "PhD / Ph.D. duration must be between 2 and 8 years",
        ),
    ],
)
def test_form_rejects_durations_outside_degree_range(
    app,
    client,
    user_factory,
    login,
    csrf_token,
    degree,
    duration,
    expected,
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    start = current - 20
    end = start + duration
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": degree,
            "start_year": str(start),
            "end_year": str(end),
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert expected in html
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


@pytest.mark.parametrize("duration", [0, 10])
def test_form_accepts_unknown_degree_zero_to_ten_years(
    app, client, user_factory, login, csrf_token, duration
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    start = current - 10
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "Custom Degree",
            "start_year": str(start),
            "end_year": str(start + duration),
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.scalar(select(Education))
        assert education is not None
        assert education.end_year - education.start_year == duration


def test_form_rejects_unknown_degree_longer_than_ten_years(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    start = current - 11
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "Custom Degree",
            "start_year": str(start),
            "end_year": str(current),
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        "For an unknown degree, the course duration must be between "
        "0 and 10 years"
    ) in html
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_form_rejects_future_start_year(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "B.Tech",
            "start_year": str(current + 1),
            "end_year": "",
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        f"Start year cannot be in the future (latest is {current})."
        in html
    )
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_form_rejects_completed_course_ending_after_current_year(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "B.Tech",
            "start_year": str(current - 4),
            "end_year": str(current + 1),
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        f"A completed course cannot end after {current}. "
        "Choose Present / pursuing if the course is not finished."
        in html
    )
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_form_rejects_end_year_without_start_year(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": "B.Tech",
            "start_year": "",
            "end_year": str(current - 1),
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        "Start year is required when an end year is entered."
        in html
    )
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_edit_education_rejects_invalid_years_without_changing_row(
    app, client, user_factory, login, csrf_token
):
    current = date.today().year
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(user_id=user_id)
        education = Education(
            profile=profile,
            institution="Example University",
            degree="B.Tech",
            start_year=current - 4,
            end_year=current - 1,
        )
        db.session.add_all([profile, education])
        db.session.commit()
        education_id = education.education_id

    login("freelancer@example.com")
    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": csrf_token(
                client,
                f"/profile/education/{education_id}/edit",
            ),
            "institution": "Updated University",
            "degree": "B.Tech",
            "start_year": str(current - 4),
            "end_year": str(current - 2),
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        "B.Tech / B.E. duration must be between 3 and 8 years"
        in html
    )
    with app.app_context():
        education = db.session.get(Education, education_id)
        assert education.institution == "Example University"
        assert education.end_year == current - 1

    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": csrf_token(
                client,
                f"/profile/education/{education_id}/edit",
            ),
            "institution": "Updated University",
            "degree": "B.Tech",
            "start_year": str(current - 4),
            "end_year": str(current),
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.get(Education, education_id)
        assert education.institution == "Updated University"
        assert education.start_year == current - 4
        assert education.end_year == current


def test_browser_script_autofills_and_validates_years():
    root_dir = Path(__file__).resolve().parents[1]
    script = (
        root_dir / "app" / "static" / "js" / "education.js"
    ).read_text(encoding="utf-8")
    assert "degree-duration-data" in script
    assert "startsWithTokens" in script
    assert "start + rule.typical_years" in script
    assert "options.autoFill" in script
    assert "option.disabled" in script
    assert "validateEducationYears" in script
    assert "Choose Present / pursuing" in script
    assert "event.preventDefault()" in script
    assert "fetchSuggestedField" in script
