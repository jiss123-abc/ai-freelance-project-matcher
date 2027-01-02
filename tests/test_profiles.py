import re
from datetime import date

from sqlalchemy import select

from app.extensions import db
from app.forms.profile import education_year_range
from app.models import (
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
    Skill,
)


def add_skills(app, *names):
    with app.app_context():
        skills = [Skill(skill_name=name, skill_type="test") for name in names]
        db.session.add_all(skills)
        db.session.commit()
        return [skill.skill_id for skill in skills]


def test_freelancer_can_update_profile_and_skills(
    app, client, user_factory, login, csrf_token
):
    python_id, flask_id = add_skills(app, "Python", "Flask")
    user_id = user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get("/profile")
    assert response.status_code == 200
    profile_html = response.get_data(as_text=True)
    assert "My Profile" in profile_html
    assert 'name="skills"' in profile_html
    assert "Python" in profile_html
    assert "Flask" in profile_html

    response = client.post(
        "/profile",
        data={
            "csrf_token": csrf_token(client, "/profile"),
            "phone_country": "+91",
            "phone": "9876543210",
            "location": "Remote",
            "bio": "Backend developer",
            "interests": "APIs and data",
            "preferred_work_areas": "Web applications",
            "skills": [str(python_id), str(flask_id)],
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    with app.app_context():
        profile = db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )
        assert profile is not None
        assert profile.phone == "+919876543210"
        assert profile.location == "Remote"
        assert profile.bio == "Backend developer"
        assert profile.interests == "APIs and data"
        assert profile.preferred_work_areas == "Web applications"
        assert {skill.skill_name for skill in profile.skills} == {
            "Python",
            "Flask",
        }


def test_freelancer_education_and_experience_crud(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Example University",
            "degree": "BS",
            "field_of_study": "Computer Science",
            "start_year": "2018",
            "end_year": "2022",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        education = db.session.scalar(select(Education))
        assert education is not None
        education_id = education.education_id
        assert education.institution == "Example University"
        assert education.start_year == 2018

    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": token,
            "institution": "Updated University",
            "degree": "M.Tech",
            "field_of_study": "Software Engineering",
            "start_year": "2019",
            "end_year": "2023",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.get(Education, education_id)
        assert education.institution == "Updated University"
        assert education.degree == "M.Tech"

    response = client.post(
        f"/profile/education/{education_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Education, education_id) is None

    response = client.post(
        "/profile/experience/new",
        data={
            "csrf_token": token,
            "job_title": "Developer",
            "company_name": "Example Co",
            "description": "Built web applications",
            "start_date": "2022-01-01",
            "end_date": "2023-06-30",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        experience = db.session.scalar(select(Experience))
        assert experience is not None
        experience_id = experience.experience_id
        assert experience.job_title == "Developer"

    response = client.post(
        f"/profile/experience/{experience_id}/edit",
        data={
            "csrf_token": token,
            "job_title": "Senior Developer",
            "company_name": "Example Co",
            "description": "Led projects",
            "start_date": "2022-01-01",
            "end_date": "",
            "currently_working": "y",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        experience = db.session.get(Experience, experience_id)
        assert experience.job_title == "Senior Developer"
        assert experience.end_date is None

    response = client.post(
        f"/profile/experience/{experience_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Experience, experience_id) is None


def test_education_year_dropdowns_span_1960_to_current_year(
    app, client, user_factory, login
):
    today = date.today()
    years = education_year_range(today)
    assert years[0] == "1960"
    assert years[-1] == str(today.year)
    assert len(years) == today.year - 1960 + 1

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    html = client.get("/profile/education/new").get_data(
        as_text=True
    )
    assert re.search(
        r'<select[^>]*name="start_year"', html
    )
    assert re.search(r'<select[^>]*name="end_year"', html)
    assert 'value="1960"' in html
    assert f'value="{today.year}"' in html
    assert f'value="{today.year + 1}"' not in html
    assert f'data-current-year="{today.year}"' in html
    assert 'id="degree-duration-data"' in html
    assert "data-education-year-hint" in html
    assert "data-education-year-error" in html
    assert "Present / pursuing" in html
    assert 'data-autocomplete="degree"' in html
    assert 'data-show-on-focus="true"' in html
    assert 'data-degree-source="degree"' in html
    assert (
        "fields adapt to the selected degree"
        in html.lower()
    )


def test_education_present_end_year_is_saved_as_empty(
    app, client, user_factory, login, csrf_token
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
            "degree": "BCA",
            "field_of_study": "Computer Applications",
            "start_year": "2020",
            "end_year": "",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.scalar(select(Education))
        assert education is not None
        assert education.start_year == 2020
        assert education.end_year is None

    profile_html = client.get("/profile").get_data(as_text=True)
    assert "Present / pursuing" in profile_html


def test_education_rejects_end_year_before_start_year(
    app, client, user_factory, login, csrf_token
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
            "degree": "B.Tech",
            "start_year": "2022",
            "end_year": "2021",
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "End year cannot be before start year." in html
    with app.app_context():
        assert db.session.scalar(select(Education)) is None


def test_edit_education_preselects_saved_and_present_years(
    app, client, user_factory, login
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(user_id=user_id)
        education = Education(
            profile=profile,
            institution="Example University",
            start_year=2018,
            end_year=None,
        )
        db.session.add_all([profile, education])
        db.session.commit()
        education_id = education.education_id

    login("freelancer@example.com")
    html = client.get(
        f"/profile/education/{education_id}/edit"
    ).get_data(as_text=True)
    assert re.search(
        r'<option[^>]*selected[^>]*value="2018"'
        r'|<option[^>]*value="2018"[^>]*selected',
        html,
    )
    assert re.search(
        r'<option[^>]*selected[^>]*value=""'
        r'|<option[^>]*value=""[^>]*selected',
        html,
    )


def test_freelancer_cannot_edit_or_delete_another_freelancers_entries(
    app, client, user_factory, login, csrf_token
):
    other_user_id = user_factory(
        "other@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(user_id=other_user_id)
        education = Education(
            profile=profile, institution="Private University"
        )
        experience = Experience(
            profile=profile, job_title="Private Role"
        )
        db.session.add_all([profile, education, experience])
        db.session.commit()
        education_id = education.education_id
        experience_id = experience.experience_id

    user_factory("attacker@example.com", role="freelancer")
    login("attacker@example.com")
    token = csrf_token(client, "/profile")

    assert (
        client.get(f"/profile/education/{education_id}/edit").status_code
        == 403
    )
    response = client.post(
        f"/profile/education/{education_id}/edit",
        data={
            "csrf_token": token,
            "institution": "Hacked University",
        },
    )
    assert response.status_code == 403
    response = client.post(
        f"/profile/education/{education_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 403

    assert (
        client.get(f"/profile/experience/{experience_id}/edit").status_code
        == 403
    )
    response = client.post(
        f"/profile/experience/{experience_id}/edit",
        data={"csrf_token": token, "job_title": "Hacked Role"},
    )
    assert response.status_code == 403
    response = client.post(
        f"/profile/experience/{experience_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 403

    with app.app_context():
        education = db.session.get(Education, education_id)
        experience = db.session.get(Experience, experience_id)
        assert education is not None
        assert education.institution == "Private University"
        assert experience is not None
        assert experience.job_title == "Private Role"


def test_client_can_update_company_profile(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory("client@example.com", role="client")
    login("client@example.com")

    assert client.get("/company").status_code == 200
    response = client.post(
        "/company",
        data={
            "csrf_token": csrf_token(client, "/company"),
            "company_name": "Acme Ltd",
            "company_description": "We build things",
            "phone_country": "+91",
            "phone": "9876543210",
            "location": "London",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    with app.app_context():
        profile = db.session.scalar(
            select(ClientProfile).where(
                ClientProfile.user_id == user_id
            )
        )
        assert profile.company_name == "Acme Ltd"
        assert profile.company_description == "We build things"
        assert profile.phone == "+919876543210"
        assert profile.location == "London"


def test_profile_route_role_and_login_checks(
    app, client, user_factory, login, csrf_token
):
    anonymous = app.test_client()
    assert anonymous.get("/profile").status_code == 302
    assert anonymous.get("/company").status_code == 302
    assert anonymous.get("/projects").status_code == 302

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    assert client.get("/company").status_code == 403
    assert client.get("/projects").status_code == 403

    client.post("/logout", data={"csrf_token": csrf_token(client, "/")})

    user_factory("client@example.com", role="client")
    login("client@example.com")
    assert client.get("/profile").status_code == 403
    assert client.get("/profile/education/new").status_code == 403


def test_profile_forms_require_csrf(app, client, user_factory, login):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    assert client.post("/profile", data={"bio": "No token"}).status_code == 400
    assert (
        client.post(
            "/profile/education/new",
            data={"institution": "No Token University"},
        ).status_code
        == 400
    )

    with app.app_context():
        profile = db.session.scalar(select(FreelancerProfile))
        assert profile is None or profile.bio is None
        assert db.session.scalar(select(Education)) is None


def test_profile_shows_seed_hint_when_no_skills_exist(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    html = client.get("/profile").get_data(as_text=True)
    assert "No skills are available yet" in html
    assert "seed-skills" in html


def test_navigation_links_for_authenticated_roles(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    html = client.get("/").get_data(as_text=True)
    assert 'href="/profile"' in html
    assert "My Profile" in html

    client.post("/logout", data={"csrf_token": csrf_token(client, "/")})

    user_factory("client@example.com", role="client")
    login("client@example.com")
    html = client.get("/").get_data(as_text=True)
    assert 'href="/company"' in html
    assert 'href="/projects"' in html
    assert "Company Profile" in html
    assert "My Projects" in html
