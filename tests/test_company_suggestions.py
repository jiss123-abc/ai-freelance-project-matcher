import json
from pathlib import Path

from sqlalchemy import select

from app.extensions import db
from app.models import Experience, FreelancerProfile
from app.suggestions import DEFAULT_DATA_DIR

DATA_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "starter_companies.json"
)


def get_company_results(client, query):
    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "company",
            "q": query,
        },
    )
    assert response.status_code == 200
    return response.get_json()["results"]


def test_company_suggestions_start_at_first_letter_and_prefix_first(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    results = get_company_results(client, "f")
    assert results
    assert len(results) <= 10
    assert results[0] == "Freelance / Self-employed"
    flags = [name.lower().startswith("f") for name in results]
    assert flags[0] is True
    assert flags == sorted(flags, reverse=True)

    assert get_company_results(client, "fr") == [
        "Freelance / Self-employed",
        "Freshworks",
    ]
    assert get_company_results(client, "free") == [
        "Freelance / Self-employed"
    ]

    results = get_company_results(client, "in")
    assert results[0] == "Infosys"
    flags = [name.lower().startswith("in") for name in results]
    assert flags[0] is True
    assert flags == sorted(flags, reverse=True)
    assert "Cochin International Airport Limited" in results

    assert results != get_company_results(client, "i")
    assert len(get_company_results(client, "a")) == 10
    assert get_company_results(client, "") == []
    assert get_company_results(client, " ") == []


def test_experience_add_and_edit_forms_request_first_letter_companies(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(user_id=user_id)
        experience = Experience(
            profile=profile,
            job_title="Software Developer",
            company_name="Infosys",
        )
        db.session.add_all([profile, experience])
        db.session.commit()
        experience_id = experience.experience_id

    login("freelancer@example.com")
    for url in (
        "/profile/experience/new",
        f"/profile/experience/{experience_id}/edit",
    ):
        html = client.get(url).get_data(as_text=True)
        assert 'data-autocomplete="company"' in html
        assert 'data-min-query-length="1"' in html


def test_starter_companies_are_expanded_labelled_and_real():
    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    assert "starter data" in payload["description"].lower()
    values = payload["values"]
    assert len(values) >= 120
    assert len(values) == len({value.casefold() for value in values})
    assert "Freelance / Self-employed" in values
    value_set = set(values)

    expected_groups = {
        "Kerala": [
            "Cochin Shipyard",
            "Federal Bank",
            "IBS Software",
            "Muthoot Finance",
            "South Indian Bank",
            "V-Guard Industries",
        ],
        "rest of India": [
            "Tata Consultancy Services",
            "Infosys",
            "Wipro",
            "Reliance Industries",
            "State Bank of India",
            "Apollo Hospitals",
            "Zoho",
            "Flipkart",
        ],
        "worldwide": [
            "Microsoft",
            "Google",
            "Amazon",
            "Siemens",
            "Toyota",
            "HSBC",
            "Pfizer",
            "Airbnb",
        ],
        "other fields": [
            "HDFC Bank",
            "Biocon",
            "Tata Motors",
            "Hindustan Unilever",
            "Taj Hotels",
            "MakeMyTrip",
            "Adobe",
            "Canva",
            "BBC",
            "Deloitte",
            "McKinsey & Company",
        ],
    }
    for companies in expected_groups.values():
        for company in companies:
            assert company in value_set


def test_free_typed_company_saves_and_is_not_shared_with_other_users(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    starter_path = DEFAULT_DATA_DIR / "starter_companies.json"
    starters_before = starter_path.read_bytes()
    custom_company = "Zzq Private Workshop"

    response = client.post(
        "/profile/experience/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/experience/new"
            ),
            "job_title": "Independent Consultant",
            "company_name": custom_company,
            "start_date": "2022-01-01",
            "currently_working": "y",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        experience = db.session.scalar(select(Experience))
        assert experience is not None
        assert experience.company_name == custom_company

    client.post(
        "/logout",
        data={"csrf_token": csrf_token(client, "/")},
    )
    user_factory("second@example.com", role="freelancer")
    login("second@example.com")

    for query in ("Zzq", "Zzq Private", "Private Workshop"):
        assert get_company_results(client, query) == []

    assert starter_path.read_bytes() == starters_before
