import json
from pathlib import Path

from app.extensions import db
from app.models import Experience, FreelancerProfile

DATA_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "starter_job_titles.json"
)


def get_results(client, query):
    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "job_title",
            "q": query,
        },
    )
    assert response.status_code == 200
    return response.get_json()["results"]


def test_job_title_suggestions_begin_at_first_letter_and_prefix_first(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    results = get_results(client, "d")
    assert results
    assert len(results) <= 10
    flags = [title.lower().startswith("d") for title in results]
    assert flags[0] is True
    assert flags == sorted(flags, reverse=True)

    # Every additional letter refines or updates the suggestion list.
    for query in ("de", "dev"):
        results = get_results(client, query)
        assert results
        assert len(results) <= 10
        assert results[0] == "DevOps Engineer"

    results = get_results(client, "de")
    assert "Software Developer" in results

    capped = get_results(client, "a")
    assert len(capped) == 10
    flags = [title.lower().startswith("a") for title in capped]
    assert flags[0] is True
    assert flags == sorted(flags, reverse=True)

    assert get_results(client, "") == []
    assert get_results(client, " ") == []


def test_one_character_suggestions_are_only_job_title_and_company(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    for category in ("degree", "institution"):
        response = client.get(
            "/api/suggestions",
            query_string={
                "category": category,
                "q": "d",
            },
        )
        assert response.status_code == 200
        assert response.get_json()["results"] == []


def test_experience_add_and_edit_forms_request_first_letter_job_titles(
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
        assert 'data-autocomplete="job_title"' in html
        assert 'data-min-query-length="1"' in html


def test_starter_job_titles_are_expanded_labelled_and_unique():
    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    assert "starter data" in payload["description"].lower()
    values = payload["values"]
    assert len(values) >= 80
    assert len(values) == len(set(values))
    value_set = set(values)

    expected_groups = {
        "IT": [
            "Software Developer",
            "Data Engineer",
            "DevOps Engineer",
        ],
        "design": [
            "Graphic Designer",
            "UI/UX Designer",
            "Motion Designer",
        ],
        "writing": [
            "Content Writer",
            "Technical Writer",
            "Copywriter",
        ],
        "marketing": [
            "Digital Marketing Specialist",
            "SEO Specialist",
            "Social Media Manager",
        ],
        "accounting": [
            "Accountant",
            "Bookkeeper",
            "Tax Consultant",
        ],
        "teaching": [
            "Teacher",
            "College Lecturer",
            "Teaching Assistant",
        ],
        "internships": [
            "Software Engineering Intern",
            "Marketing Intern",
            "Accounting Intern",
            "Teaching Intern",
        ],
    }
    for titles in expected_groups.values():
        for title in titles:
            assert title in value_set


def test_typeahead_keeps_free_typing_mouse_and_keyboard_selection():
    root_dir = Path(__file__).resolve().parents[1]
    script = (
        root_dir / "app" / "static" / "js" / "typeahead.js"
    ).read_text(encoding="utf-8")
    assert "MIN_QUERY_LENGTH = 2" in script
    assert "minQueryLength" in script
    assert "input.dataset.minQueryLength" in script
    assert 'event.key === "ArrowDown"' in script
    assert 'event.key === "ArrowUp"' in script
    assert 'event.key === "Enter"' in script
    assert 'event.key === "Escape"' in script
    assert '"mousedown"' in script
    assert '"click"' in script
    assert "input.value = value" in script
