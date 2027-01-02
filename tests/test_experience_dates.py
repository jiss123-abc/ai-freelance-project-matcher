import re
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from app.extensions import db
from app.models import Experience, FreelancerProfile


def setup_freelancer(user_factory, login):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")


def create_experience(app, user_id, start_date, end_date=None):
    with app.app_context():
        profile = FreelancerProfile(user_id=user_id)
        experience = Experience(
            profile=profile,
            job_title="Developer",
            start_date=start_date,
            end_date=end_date,
        )
        db.session.add_all([profile, experience])
        db.session.commit()
        return experience.experience_id


def post_experience(client, csrf_token, path, **fields):
    data = {"csrf_token": csrf_token(client, path)}
    data.update(fields)
    return client.post(path, data=data)


def get_experience_count(app):
    with app.app_context():
        return len(db.session.scalars(select(Experience)).all())


def test_add_and_edit_forms_have_dynamic_date_limits_and_checkbox(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    experience_id = create_experience(
        app, user_id, date.today() - timedelta(days=10)
    )
    today = date.today().isoformat()

    for path in (
        "/profile/experience/new",
        f"/profile/experience/{experience_id}/edit",
    ):
        html = client.get(path).get_data(as_text=True)
        assert f'data-today="{today}"' in html
        assert "data-experience-form" in html
        assert 'data-date-error="start_date"' in html
        assert 'data-date-error="end_date"' in html
        assert 'name="currently_working"' in html
        assert "I currently work here" in html
        assert "js/experience.js" in html
        assert "js/typeahead.js" in html

        start_tag = re.search(
            r'<input[^>]*name="start_date"[^>]*>', html
        ).group(0)
        end_tag = re.search(
            r'<input[^>]*name="end_date"[^>]*>', html
        ).group(0)
        assert f'max="{today}"' in start_tag
        assert f'max="{today}"' in end_tag
        assert "required" in start_tag


def test_edit_with_no_end_date_prefills_currently_working_and_present(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    start = date.today() - timedelta(days=100)
    experience_id = create_experience(app, user_id, start, None)

    edit_path = f"/profile/experience/{experience_id}/edit"
    html = client.get(edit_path).get_data(as_text=True)
    checkbox_tag = re.search(
        r'<input[^>]*name="currently_working"[^>]*>', html
    ).group(0)
    end_tag = re.search(
        r'<input[^>]*name="end_date"[^>]*>', html
    ).group(0)
    assert "checked" in checkbox_tag
    assert "disabled" in end_tag

    profile_html = client.get("/profile").get_data(as_text=True)
    assert f"{start.isoformat()} - Present" in profile_html


def test_edit_with_end_date_does_not_prefill_currently_working(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    start = date.today() - timedelta(days=100)
    end = date.today() - timedelta(days=10)
    experience_id = create_experience(app, user_id, start, end)

    edit_path = f"/profile/experience/{experience_id}/edit"
    html = client.get(edit_path).get_data(as_text=True)
    checkbox_tag = re.search(
        r'<input[^>]*name="currently_working"[^>]*>', html
    ).group(0)
    end_tag = re.search(
        r'<input[^>]*name="end_date"[^>]*>', html
    ).group(0)
    assert "checked" not in checkbox_tag
    assert "disabled" not in end_tag
    assert f'min="{start.isoformat()}"' in end_tag


def test_missing_and_future_start_dates_are_rejected(
    app, client, user_factory, login, csrf_token
):
    setup_freelancer(user_factory, login)
    path = "/profile/experience/new"
    today = date.today()

    missing = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date="",
        end_date=today.isoformat(),
    )
    assert missing.status_code == 200
    assert "Start date is required." in missing.get_data(as_text=True)
    assert get_experience_count(app) == 0

    future = (today + timedelta(days=1)).isoformat()
    response = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=future,
        end_date=future,
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Start date cannot be later than today." in html
    assert get_experience_count(app) == 0


def test_end_date_required_and_future_or_before_start_rejected(
    app, client, user_factory, login, csrf_token
):
    setup_freelancer(user_factory, login)
    path = "/profile/experience/new"
    today = date.today()
    start = today - timedelta(days=10)

    missing = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date="",
    )
    assert missing.status_code == 200
    html = missing.get_data(as_text=True)
    assert "End date is required unless" in html
    assert "I currently work here" in html
    assert get_experience_count(app) == 0

    future = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=(today + timedelta(days=1)).isoformat(),
    )
    assert future.status_code == 200
    assert "End date cannot be later than today." in (
        future.get_data(as_text=True)
    )
    assert get_experience_count(app) == 0

    before_start = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=(start - timedelta(days=1)).isoformat(),
    )
    assert before_start.status_code == 200
    assert "End date cannot be before start date." in (
        before_start.get_data(as_text=True)
    )
    assert get_experience_count(app) == 0

    same_day = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=start.isoformat(),
    )
    assert same_day.status_code == 302
    with app.app_context():
        experience = db.session.scalar(select(Experience))
        assert experience.start_date == start
        assert experience.end_date == start


def test_currently_working_clears_end_date_and_can_be_toggled_on_edit(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    today = date.today()
    start = today - timedelta(days=20)
    path = "/profile/experience/new"

    response = post_experience(
        client,
        csrf_token,
        path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=(today + timedelta(days=5)).isoformat(),
        currently_working="y",
    )
    assert response.status_code == 302
    with app.app_context():
        experience = db.session.scalar(select(Experience))
        assert experience.end_date is None
        experience_id = experience.experience_id

    edit_path = f"/profile/experience/{experience_id}/edit"
    edit_html = client.get(edit_path).get_data(as_text=True)
    checkbox_tag = re.search(
        r'<input[^>]*name="currently_working"[^>]*>', edit_html
    ).group(0)
    assert "checked" in checkbox_tag
    assert f"{start.isoformat()} - Present" in client.get(
        "/profile"
    ).get_data(as_text=True)

    missing_end = post_experience(
        client,
        csrf_token,
        edit_path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date="",
    )
    assert missing_end.status_code == 200
    assert "End date is required unless" in (
        missing_end.get_data(as_text=True)
    )
    with app.app_context():
        experience = db.session.get(Experience, experience_id)
        assert experience.end_date is None

    end = today - timedelta(days=1)
    completed = post_experience(
        client,
        csrf_token,
        edit_path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=end.isoformat(),
    )
    assert completed.status_code == 302
    with app.app_context():
        experience = db.session.get(Experience, experience_id)
        assert experience.end_date == end


def test_edit_can_mark_completed_entry_as_currently_working(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    start = date.today() - timedelta(days=100)
    end = date.today() - timedelta(days=10)
    experience_id = create_experience(app, user_id, start, end)
    edit_path = f"/profile/experience/{experience_id}/edit"

    response = post_experience(
        client,
        csrf_token,
        edit_path,
        job_title="Developer",
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        currently_working="y",
    )
    assert response.status_code == 302
    with app.app_context():
        experience = db.session.get(Experience, experience_id)
        assert experience.start_date == start
        assert experience.end_date is None


def test_browser_script_enforces_date_limits_disabling_and_clearing():
    root = Path(__file__).resolve().parents[1]
    script = (
        root / "app" / "static" / "js" / "experience.js"
    ).read_text(encoding="utf-8")
    assert "form.dataset.today" in script
    assert "startInput.max = today" in script
    assert "endInput.max = today" in script
    assert "endInput.min = startInput.value" in script
    assert 'endInput.value = ""' in script
    assert "endInput.disabled = true" in script
    assert "endInput.disabled = false" in script
    assert "Start date is required." in script
    assert "Start date cannot be later than today." in script
    assert "End date cannot be later than today." in script
    assert "End date cannot be before start date." in script
    assert "End date is required unless" in script
    assert "event.preventDefault()" in script
    assert not re.search(r"20\d{2}-\d{2}-\d{2}", script)
