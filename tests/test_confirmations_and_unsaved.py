import html as html_lib
import re
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from app.extensions import db
from app.models import (
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
    Project,
)


def create_freelancer_entries(app, user_id):
    start = date.today() - timedelta(days=30)
    with app.app_context():
        profile = FreelancerProfile(user_id=user_id)
        education = Education(
            profile=profile,
            institution="Example University",
        )
        experience = Experience(
            profile=profile,
            job_title="Developer",
            company_name="Example Co",
            start_date=start,
        )
        db.session.add_all([profile, education, experience])
        db.session.commit()
        return education.education_id, experience.experience_id


def create_client_project(app, user_id, title="Build an API"):
    with app.app_context():
        profile = ClientProfile(user_id=user_id, company_name="Co")
        project = Project(
            client=profile,
            title=title,
            description="Original",
            status="open",
        )
        db.session.add_all([profile, project])
        db.session.commit()
        return project.project_id


def assert_success_message(html, message):
    assert re.search(
        r"alert-success[^>]*>\s*" + re.escape(message), html
    ), f"Missing success alert: {message}"


def test_freelancer_delete_actions_open_bootstrap_confirmation_modal(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    education_id, experience_id = create_freelancer_entries(
        app, user_id
    )

    response = client.get("/profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    unescaped = html_lib.unescape(html)

    assert 'id="confirmActionModal"' in html
    assert "data-confirm-form" in html
    modal = html[html.index('id="confirmActionModal"'):]
    assert 'name="csrf_token"' in modal
    assert ">Cancel</button>" in modal
    assert ">Confirm</button>" in modal
    assert "js/confirmations.js" in html
    assert "js/unsaved.js" in html

    education_action = f"/profile/education/{education_id}/delete"
    experience_action = (
        f"/profile/experience/{experience_id}/delete"
    )
    assert f'data-confirm-action="{education_action}"' in html
    assert f'data-confirm-action="{experience_action}"' in html
    assert (
        'Delete education entry "Example University"?' in unescaped
    )
    assert (
        'Delete experience entry "Developer" at Example Co?'
        in unescaped
    )
    assert (
        f'<form method="post" action="{education_action}"' not in html
    )
    assert (
        f'<form method="post" action="{experience_action}"'
        not in html
    )


def test_project_close_and_delete_use_bootstrap_confirmation_modal(
    app, client, user_factory, login
):
    user_id = user_factory("client@example.com", role="client")
    login("client@example.com")
    project_id = create_client_project(
        app, user_id, title="Build an API"
    )

    response = client.get("/projects")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    unescaped = html_lib.unescape(html)

    assert 'id="confirmActionModal"' in html
    assert "data-confirm-form" in html
    modal = html[html.index('id="confirmActionModal"'):]
    assert 'name="csrf_token"' in modal
    assert ">Cancel</button>" in modal
    assert ">Confirm</button>" in modal
    assert "js/confirmations.js" in html
    assert "js/unsaved.js" in html

    close_action = f"/projects/{project_id}/close"
    delete_action = f"/projects/{project_id}/delete"
    assert f'data-confirm-action="{close_action}"' in html
    assert f'data-confirm-action="{delete_action}"' in html
    assert 'data-confirm-variant="warning"' in html
    assert 'data-confirm-variant="danger"' in html
    assert 'Close project "Build an API"?' in unescaped
    assert 'Delete project "Build an API"?' in unescaped
    assert "return confirm(" not in html


def test_confirmation_and_unsaved_scripts_keep_safety_behavior():
    root = Path(__file__).resolve().parents[1]
    confirmations = (
        root / "app" / "static" / "js" / "confirmations.js"
    ).read_text(encoding="utf-8")
    assert "show.bs.modal" in confirmations
    assert "event.relatedTarget" in confirmations
    assert "data-confirm-action" in confirmations
    assert "data-confirm-message" in confirmations
    assert "form.setAttribute(\"action\", action)" in confirmations
    assert "message.textContent = text" in confirmations
    assert "submitButton.disabled = !action" in confirmations

    unsaved = (
        root / "app" / "static" / "js" / "unsaved.js"
    ).read_text(encoding="utf-8")
    assert "beforeunload" in unsaved
    assert "event.preventDefault()" in unsaved
    assert 'event.returnValue = ""' in unsaved
    assert "serializeForm" in unsaved
    assert "hasEditableControl" in unsaved
    assert 'element.name === "csrf_token"' in unsaved
    assert "event.defaultPrevented" in unsaved
    assert "event.target" in unsaved


def test_freelancer_actions_show_success_messages(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")

    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Profile saved",
    )

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Example University",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Education entry added.",
    )
    with app.app_context():
        education_id = db.session.scalar(
            select(Education.education_id)
        )

    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": token,
            "institution": "Updated University",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Education entry updated.",
    )

    response = client.post(
        f"/profile/education/{education_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Education entry deleted.",
    )

    start = (date.today() - timedelta(days=30)).isoformat()
    response = client.post(
        "/profile/experience/new",
        data={
            "csrf_token": token,
            "job_title": "Developer",
            "start_date": start,
            "currently_working": "y",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Experience entry added.",
    )
    with app.app_context():
        experience_id = db.session.scalar(
            select(Experience.experience_id)
        )

    response = client.post(
        f"/profile/experience/{experience_id}/edit",
        data={
            "csrf_token": token,
            "job_title": "Senior Developer",
            "start_date": start,
            "currently_working": "y",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Experience entry updated.",
    )

    response = client.post(
        f"/profile/experience/{experience_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Experience entry deleted.",
    )


def test_client_actions_show_success_messages(
    app, client, user_factory, login, csrf_token
):
    user_factory("client@example.com", role="client")
    login("client@example.com")
    token = csrf_token(client, "/company")

    response = client.post(
        "/company",
        data={"csrf_token": token, "company_name": "Example Co"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True),
        "Profile saved",
    )

    response = client.post(
        "/projects/new",
        data={"csrf_token": token, "title": "Build an API"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True), "Project created."
    )
    with app.app_context():
        project_id = db.session.scalar(select(Project.project_id))

    response = client.post(
        f"/projects/{project_id}/edit",
        data={
            "csrf_token": token,
            "title": "Build a REST API",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True), "Project updated."
    )

    response = client.post(
        f"/projects/{project_id}/close",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True), "Project closed."
    )

    response = client.post(
        f"/projects/{project_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert_success_message(
        response.get_data(as_text=True), "Project deleted."
    )


def test_profile_delete_actions_require_csrf(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    education_id, experience_id = create_freelancer_entries(
        app, user_id
    )

    education_response = client.post(
        f"/profile/education/{education_id}/delete"
    )
    experience_response = client.post(
        f"/profile/experience/{experience_id}/delete"
    )
    assert education_response.status_code == 400
    assert experience_response.status_code == 400

    with app.app_context():
        assert db.session.get(Education, education_id) is not None
        assert (
            db.session.get(Experience, experience_id) is not None
        )
