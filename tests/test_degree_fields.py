import json
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import Education, FreelancerProfile
from app.suggestions import (
    degree_field_mapping_problems,
    degree_fields_payload,
    get_degree_fields,
    load_starter_values,
    validate_degree_field,
)


def field_input_tag(html):
    match = re.search(
        r'<input[^>]*id="field_of_study"[^>]*>', html
    )
    assert match is not None
    return match.group(0)


def hidden_field_tag(html, name):
    match = re.search(
        rf'<input[^>]*name="{name}"[^>]*>', html
    )
    assert match is not None
    return match.group(0)


def test_every_listed_degree_has_non_empty_field_list():
    problems = degree_field_mapping_problems()
    assert problems == {"missing": [], "extra": []}
    listed = load_starter_values("degree")
    assert listed
    for degree in listed:
        fields = get_degree_fields(degree)
        assert fields, f"Missing fields for {degree}"
        assert all(field.strip() for field in fields)


def test_btech_and_bcom_fields_never_mix():
    btech = get_degree_fields("B.Tech")
    bcom = get_degree_fields("B.Com")
    assert "Mechanical Engineering" in btech
    assert "Accounting" in bcom
    assert "Accounting" not in btech
    assert "Mechanical Engineering" not in bcom
    assert not (set(btech) & set(bcom))


def test_degree_field_payload_contains_every_degree():
    payload = degree_fields_payload()
    assert "b.tech" in payload
    assert "b.com" in payload
    assert "mechanical engineering" in {
        value.lower() for value in payload["b.tech"]
    }
    assert "accounting" in {
        value.lower() for value in payload["b.com"]
    }


def test_field_suggestions_require_listed_degree_and_stay_strict(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "computer",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["results"] == []

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "",
            "show_all": "1",
            "degree": "Custom Degree",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["results"] == []

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "",
            "show_all": "1",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert results
    assert len(results) <= 10
    assert "Accounting" not in results
    assert set(results).issubset(set(get_degree_fields("B.Tech")))

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "",
            "show_all": "1",
            "degree": "B.Com",
        },
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert "Accounting" in results
    assert set(results).issubset(set(get_degree_fields("B.Com")))

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "mech",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    assert "Mechanical Engineering" in response.get_json()["results"]

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "acc",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["results"] == []


def test_validate_degree_field_server_rules():
    assert (
        validate_degree_field("B.Tech", "Computer Science") is None
    )
    assert (
        validate_degree_field("B.Tech", "Accounting")
        == "Field of study must be one of the fields listed for "
        "B.Tech, or choose 'Other (type it)'."
    )
    assert (
        validate_degree_field(
            "B.Tech", "Accounting", is_other="1"
        )
        is None
    )
    assert (
        validate_degree_field("B.Tech", "", is_other="1")
        == "Enter a field of study when choosing Other (type it)."
    )
    assert (
        validate_degree_field("", "Computer Science")
        == "Choose a degree before entering a field of study."
    )
    assert (
        validate_degree_field("Custom Degree", "Anything")
        is None
    )
    assert (
        validate_degree_field(
            "B.Tech",
            "Legacy Specialisation",
            original_degree="B.Tech",
            original_field_of_study="Legacy Specialisation",
        )
        is None
    )
    assert (
        validate_degree_field(
            "B.Tech",
            "Other Legacy",
            original_degree="B.Tech",
            original_field_of_study="Legacy Specialisation",
        )
        == "Field of study must be one of the fields listed for "
        "B.Tech, or choose 'Other (type it)'."
    )
    assert (
        validate_degree_field(
            "B.Com",
            "Accounting",
            original_degree="B.Tech",
            original_field_of_study="Legacy Specialisation",
        )
        is None
    )


def test_education_form_disables_field_and_embeds_degree_fields(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    html = client.get("/profile/education/new").get_data(
        as_text=True
    )
    assert "disabled" in field_input_tag(html)
    assert "field_is_other" in html

    match = re.search(
        r'<script[^>]*id="degree-field-data"[^>]*>(.*?)</script>',
        html,
        re.S,
    )
    assert match is not None
    payload = json.loads(match.group(1))
    assert payload == degree_fields_payload()
    assert "b.tech" in payload
    assert "Accounting" not in payload["b.tech"]
    assert "Accounting" in payload["b.com"]
    assert "Other (type it)" in html


def test_form_accepts_mapped_other_and_unknown_degree_fields(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile/education/new")

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Mapped University",
            "degree": "B.Tech",
            "field_of_study": "Computer Science",
        },
    )
    assert response.status_code == 302

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Other University",
            "degree": "B.Tech",
            "field_of_study": "Marine Biology",
            "field_is_other": "1",
        },
    )
    assert response.status_code == 302

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Unknown Degree University",
            "degree": "Custom Degree",
            "field_of_study": "Free Typed Specialisation",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        profile = db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )
        entries = db.session.scalars(
            select(Education).order_by(Education.education_id)
        ).all()
        assert len(entries) == 3
        assert all(
            entry.profile_id == profile.profile_id
            for entry in entries
        )
        assert entries[0].field_of_study == "Computer Science"
        assert entries[1].field_of_study == "Marine Biology"
        assert entries[2].degree == "Custom Degree"
        assert (
            entries[2].field_of_study
            == "Free Typed Specialisation"
        )


@pytest.mark.parametrize(
    "degree,field,other,expected",
    [
        (
            "B.Tech",
            "Accounting",
            "",
            "Field of study must be one of the fields listed for "
            "B.Tech",
        ),
        (
            "",
            "Computer Science",
            "",
            "Choose a degree before entering a field of study.",
        ),
        (
            "B.Tech",
            "",
            "1",
            "Enter a field of study when choosing "
            "Other (type it).",
        ),
    ],
)
def test_form_rejects_invalid_degree_field_combinations(
    app,
    client,
    user_factory,
    login,
    csrf_token,
    degree,
    field,
    other,
    expected,
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": "Example University",
            "degree": degree,
            "field_of_study": field,
            "field_is_other": other,
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert expected in html
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_edit_preserves_legacy_entry_and_allows_valid_mapped_update(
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
            institution="Legacy University",
            degree="B.Tech",
            field_of_study="Legacy Specialisation",
            start_year=current - 4,
            end_year=current,
        )
        db.session.add_all([profile, education])
        db.session.commit()
        education_id = education.education_id

    login("freelancer@example.com")
    html = client.get(
        f"/profile/education/{education_id}/edit"
    ).get_data(as_text=True)
    assert "disabled" not in field_input_tag(html)
    assert 'value="1"' in hidden_field_tag(html, "field_is_other")
    assert 'value="Legacy Specialisation"' in field_input_tag(
        html
    )

    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": csrf_token(
                client,
                f"/profile/education/{education_id}/edit",
            ),
            "institution": "Renamed Legacy University",
            "degree": "B.Tech",
            "field_of_study": "Legacy Specialisation",
            "start_year": str(current - 4),
            "end_year": str(current),
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.get(Education, education_id)
        assert (
            education.institution == "Renamed Legacy University"
        )
        assert education.field_of_study == "Legacy Specialisation"

    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": csrf_token(
                client,
                f"/profile/education/{education_id}/edit",
            ),
            "institution": "Renamed Legacy University",
            "degree": "B.Tech",
            "field_of_study": "Computer Science",
            "start_year": str(current - 4),
            "end_year": str(current),
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.get(Education, education_id)
        assert education.field_of_study == "Computer Science"


def test_browser_scripts_gate_fields_and_support_other_option():
    root_dir = Path(__file__).resolve().parents[1]
    education_script = (
        root_dir / "app" / "static" / "js" / "education.js"
    ).read_text(encoding="utf-8")
    typeahead_script = (
        root_dir / "app" / "static" / "js" / "typeahead.js"
    ).read_text(encoding="utf-8")

    assert "degree-field-data" in education_script
    assert "field_is_other" in education_script
    assert "refreshFieldForDegree" in education_script
    assert "fieldFitsDegree" in education_script
    assert "fieldInput.disabled" in education_script
    assert "setFieldOther" in education_script
    assert "Other (type it)" in typeahead_script
    assert "other: true" in typeahead_script
    assert "otherFieldItem" in typeahead_script
    assert "event.detail.other" in education_script
