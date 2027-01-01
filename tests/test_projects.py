from sqlalchemy import select

from app.extensions import db
from app.models import ClientProfile, Project, Skill


def add_skills(app, *names):
    with app.app_context():
        skills = [Skill(skill_name=name, skill_type="test") for name in names]
        db.session.add_all(skills)
        db.session.commit()
        return [skill.skill_id for skill in skills]


def create_client_project(app, client_email, title="Existing project"):
    with app.app_context():
        from app.models import User

        user = db.session.scalar(
            select(User).where(User.email == client_email)
        )
        if user.client_profile is None:
            profile = ClientProfile(user_id=user.user_id, company_name="Co")
            db.session.add(profile)
            db.session.flush()
        else:
            profile = user.client_profile
        project = Project(
            client_id=profile.client_id,
            title=title,
            description="Original",
            status="open",
        )
        db.session.add(project)
        db.session.commit()
        return project.project_id


def test_client_can_create_edit_close_and_delete_project(
    app, client, user_factory, login, csrf_token
):
    python_id, flask_id = add_skills(app, "Python", "Flask")
    user_factory("client@example.com", role="client")
    login("client@example.com")
    token = csrf_token(client, "/projects")

    response = client.post(
        "/projects/new",
        data={
            "csrf_token": token,
            "title": "Build an API",
            "description": "Flask API with database",
            "skills": [str(python_id), str(flask_id)],
        },
    )
    assert response.status_code == 302

    with app.app_context():
        project = db.session.scalar(
            select(Project).where(Project.title == "Build an API")
        )
        assert project is not None
        project_id = project.project_id
        assert project.status == "open"
        assert {skill.skill_name for skill in project.skills} == {
            "Python",
            "Flask",
        }

    response = client.post(
        f"/projects/{project_id}/edit",
        data={
            "csrf_token": token,
            "title": "Build a REST API",
            "description": "Updated description",
            "skills": [str(python_id)],
        },
    )
    assert response.status_code == 302
    with app.app_context():
        project = db.session.get(Project, project_id)
        assert project.title == "Build a REST API"
        assert project.description == "Updated description"
        assert {skill.skill_name for skill in project.skills} == {"Python"}

    response = client.post(
        f"/projects/{project_id}/close",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    with app.app_context():
        project = db.session.get(Project, project_id)
        assert project.status == "closed"

    list_html = client.get("/projects").get_data(as_text=True)
    assert "Build a REST API" in list_html
    assert "closed" in list_html

    response = client.post(
        f"/projects/{project_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(Project, project_id) is None


def test_client_cannot_edit_close_or_delete_another_clients_project(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python")
    user_factory("owner@example.com", role="client")
    project_id = create_client_project(
        app, "owner@example.com", title="Owner project"
    )

    user_factory("other@example.com", role="client")
    login("other@example.com")
    token = csrf_token(client, "/projects")

    list_html = client.get("/projects").get_data(as_text=True)
    assert "Owner project" not in list_html

    assert client.get(f"/projects/{project_id}/edit").status_code == 403

    response = client.post(
        f"/projects/{project_id}/edit",
        data={
            "csrf_token": token,
            "title": "Hacked title",
            "description": "Hacked",
        },
    )
    assert response.status_code == 403

    response = client.post(
        f"/projects/{project_id}/close",
        data={"csrf_token": token},
    )
    assert response.status_code == 403

    response = client.post(
        f"/projects/{project_id}/delete",
        data={"csrf_token": token},
    )
    assert response.status_code == 403

    with app.app_context():
        project = db.session.get(Project, project_id)
        assert project is not None
        assert project.title == "Owner project"
        assert project.status == "open"


def test_project_actions_require_csrf(
    app, client, user_factory, login
):
    user_factory("client@example.com", role="client")
    project_id = create_client_project(
        app, "client@example.com", title="CSRF project"
    )
    login("client@example.com")

    response = client.post(
        "/projects/new",
        data={"title": "No CSRF project"},
    )
    assert response.status_code == 400

    response = client.post(f"/projects/{project_id}/close")
    assert response.status_code == 400

    response = client.post(f"/projects/{project_id}/delete")
    assert response.status_code == 400

    with app.app_context():
        project = db.session.get(Project, project_id)
        assert project is not None
        assert project.status == "open"
        no_csrf_project = db.session.scalar(
            select(Project).where(Project.title == "No CSRF project")
        )
        assert no_csrf_project is None


def test_project_form_shows_seed_hint_when_no_skills_exist(
    app, client, user_factory, login
):
    user_factory("client@example.com", role="client")
    login("client@example.com")

    html = client.get("/projects/new").get_data(as_text=True)
    assert "No skills are available yet" in html
    assert "seed-skills" in html


def test_project_route_role_checks(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")
    assert client.get("/projects").status_code == 403
    assert client.get("/projects/new").status_code == 403
    response = client.post(
        "/projects/new",
        data={"csrf_token": token, "title": "Not allowed"},
    )
    assert response.status_code == 403
    with app.app_context():
        assert db.session.scalar(select(Project)) is None
