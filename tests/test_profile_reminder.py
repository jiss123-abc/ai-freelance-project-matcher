from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.extensions import db
from app.models import (
    Education,
    Experience,
    FreelancerProfile,
    Skill,
)
from app.routes.profile import is_profile_outdated, six_months_before

OLD_TIMESTAMP = datetime(2000, 1, 1)


def set_profile_updated_at(app, user_id, value):
    with app.app_context():
        profile = db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )
        assert profile is not None
        profile.updated_at = value
        db.session.commit()


def get_profile_updated_at(app, user_id):
    with app.app_context():
        return db.session.scalar(
            select(FreelancerProfile.updated_at).where(
                FreelancerProfile.user_id == user_id
            )
        )


def test_profile_save_and_skill_change_update_updated_at(
    app, client, user_factory, login, csrf_token
):
    with app.app_context():
        skill = Skill(
            skill_name="Python", skill_type="technical"
        )
        db.session.add(skill)
        db.session.commit()
        skill_id = skill.skill_id

    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")
    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)

    first = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
            "skills": [str(skill_id)],
        },
    )
    assert first.status_code == 302
    first_updated = get_profile_updated_at(app, user_id)
    assert first_updated > OLD_TIMESTAMP

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    second = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
        },
    )
    assert second.status_code == 302
    second_updated = get_profile_updated_at(app, user_id)
    assert second_updated > OLD_TIMESTAMP


def test_education_changes_update_profile_updated_at(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Example University",
        },
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP
    with app.app_context():
        education_id = db.session.scalar(
            select(Education.education_id)
        )

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": token,
            "institution": "Updated University",
        },
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        f"/profile/education/{education_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP


def test_experience_changes_update_profile_updated_at(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")
    start = (date.today() - timedelta(days=30)).isoformat()

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        "/profile/experience/new",
        data={
            "csrf_token": token,
            "job_title": "Developer",
            "start_date": start,
            "currently_working": "y",
        },
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP
    with app.app_context():
        experience_id = db.session.scalar(
            select(Experience.experience_id)
        )

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        f"/profile/experience/{experience_id}/edit",
        data={
            "csrf_token": token,
            "job_title": "Senior Developer",
            "start_date": start,
            "currently_working": "y",
        },
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP

    set_profile_updated_at(app, user_id, OLD_TIMESTAMP)
    response = client.post(
        f"/profile/experience/{experience_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > OLD_TIMESTAMP


def test_profile_shows_last_updated_and_dismissible_stale_reminder(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    assert client.get("/profile").status_code == 200

    recent_date = date.today() - timedelta(days=30)
    set_profile_updated_at(
        app,
        user_id,
        datetime.combine(recent_date, datetime.min.time()),
    )
    recent_html = client.get("/profile").get_data(as_text=True)
    assert f"Last updated: {recent_date.isoformat()}" in recent_html
    assert "data-profile-reminder" not in recent_html
    assert "more than 6 months ago" not in recent_html

    stale_date = date.today() - timedelta(days=200)
    stale_timestamp = datetime.combine(
        stale_date, datetime.min.time()
    )
    set_profile_updated_at(app, user_id, stale_timestamp)
    stale_html = client.get("/profile").get_data(as_text=True)
    assert f"Last updated: {stale_date.isoformat()}" in stale_html
    assert "data-profile-reminder" in stale_html
    assert "alert-dismissible" in stale_html
    assert 'data-bs-dismiss="alert"' in stale_html
    assert "Please review your profile." in stale_html

    token = csrf_token(client, "/profile")
    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
        },
    )
    assert response.status_code == 302
    assert get_profile_updated_at(app, user_id) > stale_timestamp
    refreshed = client.get("/profile").get_data(as_text=True)
    assert "Last updated:" in refreshed
    assert "data-profile-reminder" not in refreshed


def test_profile_outdated_uses_six_calendar_months():
    assert is_profile_outdated(
        datetime(2026, 1, 1), today=date(2026, 7, 2)
    ) is True
    assert is_profile_outdated(
        datetime(2026, 1, 2), today=date(2026, 7, 2)
    ) is False
    assert is_profile_outdated(
        datetime(2026, 1, 3), today=date(2026, 7, 2)
    ) is False
    assert six_months_before(date(2026, 8, 31)) == date(2026, 2, 28)
    assert six_months_before(date(2024, 8, 31)) == date(2024, 2, 29)
