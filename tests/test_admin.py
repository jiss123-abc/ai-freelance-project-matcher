import csv
import io

from sqlalchemy import func, select

from app.extensions import db
from app.models import (
    Application,
    ClientProfile,
    FreelancerProfile,
    Project,
    Skill,
    User,
)
from app.models.associations import freelancer_skills, project_skills


def add_skills(app, *names):
    with app.app_context():
        result = {}
        for name in names:
            skill = db.session.scalar(
                select(Skill).where(Skill.skill_name == name)
            )
            if skill is None:
                skill = Skill(skill_name=name, skill_type="test")
                db.session.add(skill)
                db.session.flush()
            result[name] = skill.skill_id
        db.session.commit()
        return result


def create_client_project(
    app,
    client_email,
    title="Project",
    description="",
    skill_names=(),
    status="open",
    company_name="Client Co",
):
    with app.app_context():
        user = db.session.scalar(
            select(User).where(User.email == client_email)
        )
        assert user is not None
        profile = user.client_profile
        if profile is None:
            profile = ClientProfile(
                user_id=user.user_id, company_name=company_name
            )
            db.session.add(profile)
            db.session.flush()
        project = Project(
            client_id=profile.client_id,
            title=title,
            description=description or None,
            status=status,
        )
        if skill_names:
            project.skills = db.session.scalars(
                select(Skill).where(Skill.skill_name.in_(skill_names))
            ).all()
        db.session.add(project)
        db.session.commit()
        return project.project_id


def create_freelancer_profile(app, email, skill_names=()):
    with app.app_context():
        user = db.session.scalar(
            select(User).where(User.email == email)
        )
        assert user is not None
        profile = user.freelancer_profile
        if profile is None:
            profile = FreelancerProfile(user_id=user.user_id)
            db.session.add(profile)
            db.session.flush()
        if skill_names:
            profile.skills = db.session.scalars(
                select(Skill).where(Skill.skill_name.in_(skill_names))
            ).all()
        db.session.commit()
        return profile.profile_id


def create_application(
    app,
    project_id,
    profile_id,
    status="pending",
    score=50.0,
):
    with app.app_context():
        application = Application(
            project_id=project_id,
            profile_id=profile_id,
            status=status,
            match_score=score,
        )
        db.session.add(application)
        db.session.commit()
        return application.application_id


def get_user_id(app, email):
    with app.app_context():
        user = db.session.scalar(
            select(User).where(User.email == email)
        )
        assert user is not None
        return user.user_id


def get_skill_id(app, name):
    with app.app_context():
        return db.session.scalar(
            select(Skill.skill_id).where(Skill.skill_name == name)
        )


def logout(client, csrf_token):
    token = csrf_token(client, "/")
    response = client.post("/logout", data={"csrf_token": token})
    assert response.status_code == 302


def parse_csv(response):
    text = response.get_data(as_text=True)
    return list(csv.reader(io.StringIO(text)))


def test_admin_pages_and_exports_require_admin_role(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python")
    admin_id = user_factory("admin@example.com", role="admin")
    user_factory("client@example.com", role="client")
    user_factory("freelancer@example.com", role="freelancer")
    project_id = create_client_project(
        app,
        "client@example.com",
        title="Access project",
        skill_names=["Python"],
    )
    profile_id = create_freelancer_profile(
        app, "freelancer@example.com"
    )
    create_application(app, project_id, profile_id)

    admin_paths = [
        "/admin",
        "/admin/users",
        f"/admin/users/{admin_id}/edit",
        "/admin/projects",
        f"/admin/projects/{project_id}/edit",
        "/admin/skills",
        "/admin/skills/new",
        "/admin/analytics",
        "/admin/analytics/export/skill-demand.csv",
    ]
    for path in admin_paths:
        response = client.get(path)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    login("freelancer@example.com")
    for path in admin_paths:
        assert client.get(path).status_code == 403
    logout(client, csrf_token)

    login("client@example.com")
    for path in admin_paths:
        assert client.get(path).status_code == 403
    client_token = csrf_token(client, "/")
    user_id = get_user_id(app, "freelancer@example.com")
    skill_id = get_skill_id(app, "Python")
    for path in [
        f"/admin/users/{user_id}/delete",
        f"/admin/projects/{project_id}/delete",
        f"/admin/skills/{skill_id}/delete",
        f"/admin/users/{user_id}/edit",
    ]:
        response = client.post(
            path,
            data={
                "csrf_token": client_token,
                "full_name": "Hacked",
                "email": "hacked@example.com",
                "role": "admin",
                "skill_name": "Hacked",
            },
        )
        assert response.status_code == 403
    with app.app_context():
        assert db.session.get(User, user_id) is not None
        assert db.session.get(Project, project_id) is not None
        assert db.session.get(Skill, skill_id) is not None
    logout(client, csrf_token)

    login("admin@example.com")
    for path in admin_paths:
        assert client.get(path).status_code == 200
    assert (
        client.get(
            "/admin/analytics/export/not-a-report.csv"
        ).status_code
        == 404
    )


def test_admin_manages_users_and_cannot_delete_self(
    app, client, user_factory, login, csrf_token
):
    admin_id = user_factory(
        "admin@example.com",
        role="admin",
        full_name="Admin User",
    )
    other_id = user_factory(
        "other@example.com",
        role="freelancer",
        full_name="Other Person",
    )
    taken_id = user_factory(
        "taken@example.com",
        role="client",
        full_name="Taken Email",
    )
    profile_id = create_freelancer_profile(
        app, "other@example.com"
    )
    login("admin@example.com")

    html = client.get("/admin/users").get_data(as_text=True)
    assert "admin@example.com" in html
    assert "other@example.com" in html
    assert 'id="confirmActionModal"' in html
    assert f"/admin/users/{other_id}/delete" in html
    assert f"/admin/users/{admin_id}/delete" not in html
    assert "Your account" in html

    filtered = client.get(
        "/admin/users?q=other"
    ).get_data(as_text=True)
    assert "other@example.com" in filtered
    assert "admin@example.com" not in filtered

    token = csrf_token(client, "/admin/users")
    missing_csrf = client.post(
        f"/admin/users/{other_id}/edit",
        data={
            "full_name": "No CSRF",
            "email": "no-csrf@example.com",
            "role": "client",
        },
    )
    assert missing_csrf.status_code == 400

    updated = client.post(
        f"/admin/users/{other_id}/edit",
        data={
            "csrf_token": token,
            "full_name": "Updated Person",
            "email": "Updated@Example.com",
            "role": "client",
        },
    )
    assert updated.status_code == 302
    with app.app_context():
        user = db.session.get(User, other_id)
        assert user.full_name == "Updated Person"
        assert user.email == "updated@example.com"
        assert user.role == "client"

    duplicate = client.post(
        f"/admin/users/{other_id}/edit",
        data={
            "csrf_token": token,
            "full_name": "Updated Person",
            "email": "taken@example.com",
            "role": "client",
        },
    )
    assert duplicate.status_code == 200
    assert "already exists" in duplicate.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(User, other_id).email == "updated@example.com"
        assert db.session.get(User, taken_id).email == "taken@example.com"

    self_delete_without_csrf = client.post(
        f"/admin/users/{admin_id}/delete", data={}
    )
    assert self_delete_without_csrf.status_code == 400
    with app.app_context():
        assert db.session.get(User, admin_id) is not None

    self_delete = client.post(
        f"/admin/users/{admin_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert self_delete.status_code == 200
    assert "cannot delete your own account" in self_delete.get_data(
        as_text=True
    )
    with app.app_context():
        assert db.session.get(User, admin_id) is not None

    delete_without_csrf = client.post(
        f"/admin/users/{other_id}/delete", data={}
    )
    assert delete_without_csrf.status_code == 400
    with app.app_context():
        assert db.session.get(User, other_id) is not None

    deleted = client.post(
        f"/admin/users/{other_id}/delete",
        data={"csrf_token": token},
    )
    assert deleted.status_code == 302
    with app.app_context():
        assert db.session.get(User, other_id) is None
        assert db.session.get(FreelancerProfile, profile_id) is None


def test_admin_manages_projects_with_csrf_and_confirmation(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python", "SQL", "Flask")
    user_factory("admin@example.com", role="admin")
    user_factory("client@example.com", role="client")
    user_factory("freelancer@example.com", role="freelancer")
    project_id = create_client_project(
        app,
        "client@example.com",
        title="Original Project",
        description="Original description",
        skill_names=["Python", "SQL"],
        company_name="Example Company",
    )
    profile_id = create_freelancer_profile(
        app, "freelancer@example.com"
    )
    application_id = create_application(
        app, project_id, profile_id
    )
    login("admin@example.com")

    html = client.get("/admin/projects").get_data(as_text=True)
    assert "Original Project" in html
    assert "Example Company" in html
    assert "1 application" in html
    assert 'id="confirmActionModal"' in html
    assert f'data-confirm-action="/admin/projects/{project_id}/delete"' in html
    assert f"/admin/projects/{project_id}/edit" in html

    assert client.get(
        f"/admin/projects/{project_id}/edit"
    ).status_code == 200
    token = csrf_token(client, "/admin/projects")

    missing_csrf_edit = client.post(
        f"/admin/projects/{project_id}/edit",
        data={
            "title": "Hacked title",
            "description": "Hacked",
            "skills": [str(get_skill_id(app, "SQL"))],
        },
    )
    assert missing_csrf_edit.status_code == 400
    with app.app_context():
        assert db.session.get(Project, project_id).title == "Original Project"

    sql_id = get_skill_id(app, "SQL")
    flask_id = get_skill_id(app, "Flask")
    updated = client.post(
        f"/admin/projects/{project_id}/edit",
        data={
            "csrf_token": token,
            "title": "Updated Project",
            "description": "Updated description",
            "skills": [str(sql_id), str(flask_id)],
        },
    )
    assert updated.status_code == 302
    with app.app_context():
        project = db.session.get(Project, project_id)
        assert project.title == "Updated Project"
        assert project.description == "Updated description"
        assert {skill.skill_name for skill in project.skills} == {
            "SQL",
            "Flask",
        }

    close_no_csrf = client.post(
        f"/admin/projects/{project_id}/close", data={}
    )
    assert close_no_csrf.status_code == 400
    assert client.post(
        f"/admin/projects/{project_id}/close",
        data={"csrf_token": token},
    ).status_code == 302
    with app.app_context():
        assert db.session.get(Project, project_id).status == "closed"

    assert client.post(
        f"/admin/projects/{project_id}/reopen",
        data={"csrf_token": token},
    ).status_code == 302
    with app.app_context():
        assert db.session.get(Project, project_id).status == "open"

    delete_no_csrf = client.post(
        f"/admin/projects/{project_id}/delete", data={}
    )
    assert delete_no_csrf.status_code == 400
    with app.app_context():
        assert db.session.get(Project, project_id) is not None

    deleted = client.post(
        f"/admin/projects/{project_id}/delete",
        data={"csrf_token": token},
    )
    assert deleted.status_code == 302
    with app.app_context():
        assert db.session.get(Project, project_id) is None
        assert db.session.get(Application, application_id) is None


def test_admin_manages_skills_and_duplicate_names(
    app, client, user_factory, login, csrf_token
):
    python_id = add_skills(app, "Python", "SQL")["Python"]
    user_factory("admin@example.com", role="admin")
    user_factory("client@example.com", role="client")
    user_factory("freelancer@example.com", role="freelancer")
    project_id = create_client_project(
        app,
        "client@example.com",
        title="Skill project",
        skill_names=["Python"],
    )
    profile_id = create_freelancer_profile(
        app, "freelancer@example.com", skill_names=["Python"]
    )
    login("admin@example.com")

    html = client.get("/admin/skills").get_data(as_text=True)
    assert "Python" in html
    assert "SQL" in html
    assert 'id="confirmActionModal"' in html
    assert f'data-confirm-action="/admin/skills/{python_id}/delete"' in html
    assert f"/admin/skills/{python_id}/edit" in html

    assert client.get("/admin/skills/new").status_code == 200
    token = csrf_token(client, "/admin/skills")

    no_csrf = client.post(
        "/admin/skills/new",
        data={"skill_name": "Rust", "skill_type": "language"},
    )
    assert no_csrf.status_code == 400
    assert get_skill_id(app, "Rust") is None

    added = client.post(
        "/admin/skills/new",
        data={
            "csrf_token": token,
            "skill_name": "  Rust  ",
            "skill_type": "  language  ",
        },
    )
    assert added.status_code == 302
    with app.app_context():
        rust = db.session.scalar(
            select(Skill).where(Skill.skill_name == "Rust")
        )
        assert rust is not None
        assert rust.skill_type == "language"

    duplicate = client.post(
        "/admin/skills/new",
        data={
            "csrf_token": token,
            "skill_name": "python",
            "skill_type": "language",
        },
    )
    assert duplicate.status_code == 200
    assert "already exists" in duplicate.get_data(as_text=True)

    blank = client.post(
        "/admin/skills/new",
        data={
            "csrf_token": token,
            "skill_name": "   ",
            "skill_type": "",
        },
    )
    assert blank.status_code == 200
    with app.app_context():
        assert db.session.scalar(
            select(func.count(Skill.skill_id))
        ) == 3

    assert client.get(
        f"/admin/skills/{python_id}/edit"
    ).status_code == 200
    edit_no_csrf = client.post(
        f"/admin/skills/{python_id}/edit",
        data={"skill_name": "Hacked", "skill_type": "x"},
    )
    assert edit_no_csrf.status_code == 400
    with app.app_context():
        assert db.session.get(Skill, python_id).skill_name == "Python"

    edited = client.post(
        f"/admin/skills/{python_id}/edit",
        data={
            "csrf_token": token,
            "skill_name": "Python 3",
            "skill_type": "language",
        },
    )
    assert edited.status_code == 302
    with app.app_context():
        assert db.session.get(Skill, python_id).skill_name == "Python 3"

    duplicate_edit = client.post(
        f"/admin/skills/{python_id}/edit",
        data={
            "csrf_token": token,
            "skill_name": "sql",
            "skill_type": "database",
        },
    )
    assert duplicate_edit.status_code == 200
    assert "already exists" in duplicate_edit.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(Skill, python_id).skill_name == "Python 3"

    delete_no_csrf = client.post(
        f"/admin/skills/{python_id}/delete", data={}
    )
    assert delete_no_csrf.status_code == 400
    with app.app_context():
        assert db.session.get(Skill, python_id) is not None

    deleted = client.post(
        f"/admin/skills/{python_id}/delete",
        data={"csrf_token": token},
    )
    assert deleted.status_code == 302
    with app.app_context():
        assert db.session.get(Skill, python_id) is None
        project = db.session.get(Project, project_id)
        profile = db.session.get(FreelancerProfile, profile_id)
        assert project is not None and project.skills == []
        assert profile is not None and profile.skills == []
        assert db.session.scalar(
            select(func.count()).select_from(project_skills)
        ) == 0
        assert db.session.scalar(
            select(func.count()).select_from(freelancer_skills)
        ) == 0


def test_analytics_page_and_csv_exports(
    app, client, user_factory, login
):
    add_skills(app, "Python", "SQL", "Rust")
    user_factory("admin@example.com", role="admin")
    user_factory("client@example.com", role="client")
    user_factory("f1@example.com", role="freelancer")
    user_factory("f2@example.com", role="freelancer")
    user_factory("f3@example.com", role="freelancer")
    f1 = create_freelancer_profile(
        app, "f1@example.com", skill_names=["Python"]
    )
    f2 = create_freelancer_profile(app, "f2@example.com")
    f3 = create_freelancer_profile(
        app, "f3@example.com", skill_names=["SQL"]
    )
    alpha_id = create_client_project(
        app,
        "client@example.com",
        title="Alpha API",
        skill_names=["Python", "SQL"],
    )
    create_client_project(
        app,
        "client@example.com",
        title="Beta Report",
        skill_names=["Python"],
        status="closed",
    )
    create_client_project(
        app,
        "client@example.com",
        title="Gamma Empty",
    )
    create_application(app, alpha_id, f1, status="accepted", score=80.0)
    create_application(app, alpha_id, f2, status="rejected", score=40.0)
    create_application(app, alpha_id, f3, status="pending", score=60.0)
    login("admin@example.com")

    html = client.get("/admin/analytics").get_data(as_text=True)
    assert "Marketplace Analytics" in html
    assert "50.00%" in html
    assert "Alpha API" in html
    assert "Beta Report" in html
    assert "Gamma Empty" in html
    assert "Python" in html
    assert "SQL" in html
    assert "80.00 / 100" in html
    assert "40.00 / 100" in html
    assert "60.00 / 100" in html
    for chart_id in [
        "skillDemandChart",
        "missingSkillsChart",
        "applicationsPerProjectChart",
        "acceptanceChart",
        "matchScoreChart",
    ]:
        assert f'id="{chart_id}"' in html
    for report in [
        "skill-demand",
        "missing-skills",
        "applications-per-project",
        "acceptance-rate",
        "match-score-acceptance",
    ]:
        assert f"/admin/analytics/export/{report}.csv" in html
    assert "chart.js" in html.lower()

    expected_files = {
        "skill-demand": "skill_demand.csv",
        "missing-skills": "missing_skills.csv",
        "applications-per-project": "applications_per_project.csv",
        "acceptance-rate": "acceptance_rate.csv",
        "match-score-acceptance": "match_score_acceptance.csv",
    }
    responses = {}
    for report, filename in expected_files.items():
        response = client.get(
            f"/admin/analytics/export/{report}.csv"
        )
        assert response.status_code == 200
        assert response.mimetype == "text/csv"
        assert "attachment" in response.headers["Content-Disposition"]
        assert filename in response.headers["Content-Disposition"]
        responses[report] = response

    skill_rows = {
        row["skill_name"]: row
        for row in csv.DictReader(
            io.StringIO(
                responses["skill-demand"].get_data(as_text=True)
            )
        )
    }
    assert skill_rows["Python"]["project_count"] == "2"
    assert skill_rows["Python"]["open_project_count"] == "1"
    assert skill_rows["SQL"]["project_count"] == "1"
    assert skill_rows["SQL"]["open_project_count"] == "1"
    assert skill_rows["Rust"]["project_count"] == "0"
    assert skill_rows["Rust"]["open_project_count"] == "0"

    missing_rows = {
        row["skill_name"]: row
        for row in csv.DictReader(
            io.StringIO(
                responses["missing-skills"].get_data(as_text=True)
            )
        )
    }
    assert missing_rows["SQL"]["missing_application_count"] == "2"
    assert missing_rows["Python"]["missing_application_count"] == "2"
    assert "Rust" not in missing_rows

    project_rows = {
        row["project_title"]: row
        for row in csv.DictReader(
            io.StringIO(
                responses[
                    "applications-per-project"
                ].get_data(as_text=True)
            )
        )
    }
    assert project_rows["Alpha API"]["application_count"] == "3"
    assert project_rows["Beta Report"]["application_count"] == "0"
    assert project_rows["Gamma Empty"]["application_count"] == "0"

    acceptance_rows = list(
        csv.DictReader(
            io.StringIO(
                responses["acceptance-rate"].get_data(as_text=True)
            )
        )
    )
    assert len(acceptance_rows) == 1
    assert acceptance_rows[0]["accepted"] == "1"
    assert acceptance_rows[0]["rejected"] == "1"
    assert acceptance_rows[0]["pending"] == "1"
    assert acceptance_rows[0]["decided"] == "2"
    assert float(acceptance_rows[0]["acceptance_rate"]) == 0.5

    match_rows = {
        row["status"]: row
        for row in csv.DictReader(
            io.StringIO(
                responses[
                    "match-score-acceptance"
                ].get_data(as_text=True)
            )
        )
    }
    assert float(match_rows["accepted"]["average_match_score"]) == 80.0
    assert float(match_rows["rejected"]["average_match_score"]) == 40.0
    assert float(match_rows["pending"]["average_match_score"]) == 60.0
    assert match_rows["accepted"]["scored_application_count"] == "1"
    assert match_rows["rejected"]["scored_application_count"] == "1"
    assert match_rows["pending"]["scored_application_count"] == "1"


def test_csv_exports_block_spreadsheet_formula_injection(
    app, client, user_factory, login
):
    malicious_names = [
        '=HYPERLINK("http://evil.example")',
        "+SUM(1,2)",
        "-2+3",
        "@SUM(A1:A2)",
        "\t=1+1",
    ]
    with app.app_context():
        skills = []
        for name in malicious_names:
            skill = Skill(
                skill_name=name,
                skill_type="=1+1" if name.startswith("=") else "test",
            )
            db.session.add(skill)
            skills.append(skill)
        db.session.commit()
        skill_names = [skill.skill_name for skill in skills]

    user_factory("admin@example.com", role="admin")
    user_factory("client@example.com", role="client")
    user_factory("freelancer@example.com", role="freelancer")
    create_client_project(
        app,
        "client@example.com",
        title="+Project Title",
        skill_names=skill_names,
    )
    profile_id = create_freelancer_profile(
        app, "freelancer@example.com"
    )
    with app.app_context():
        project_id = db.session.scalar(
            select(Project.project_id)
        )
    create_application(app, project_id, profile_id)
    login("admin@example.com")

    dangerous_starts = ("=", "+", "-", "@", "\t", "\r")
    for report in [
        "skill-demand",
        "missing-skills",
        "applications-per-project",
    ]:
        response = client.get(
            f"/admin/analytics/export/{report}.csv"
        )
        assert response.status_code == 200
        rows = parse_csv(response)
        flat_cells = [cell for row in rows[1:] for cell in row]
        assert any(cell.startswith("'") for cell in flat_cells)
        for cell in flat_cells:
            assert not cell.startswith(dangerous_starts)
            assert not cell.lstrip(" \t\r\n").startswith(
                dangerous_starts
            )

    skill_demand_rows = parse_csv(
        client.get("/admin/analytics/export/skill-demand.csv")
    )
    assert any(
        cell.startswith("'=HYPERLINK") or cell.startswith("'=1+1")
        for row in skill_demand_rows[1:]
        for cell in row
    )
    project_rows = parse_csv(
        client.get(
            "/admin/analytics/export/applications-per-project.csv"
        )
    )
    assert any(
        "'+Project Title" in row for row in project_rows[1:]
    )


def test_admin_and_analytics_handle_empty_marketplace_data(
    app, client, user_factory, login
):
    user_factory("admin@example.com", role="admin")
    login("admin@example.com")

    assert client.get("/admin").status_code == 200
    projects_html = client.get(
        "/admin/projects"
    ).get_data(as_text=True)
    assert "No projects have been posted yet." in projects_html
    skills_html = client.get("/admin/skills").get_data(as_text=True)
    assert "No skills have been added yet." in skills_html

    analytics_html = client.get(
        "/admin/analytics"
    ).get_data(as_text=True)
    assert analytics_html.count("No data yet.") == 4
    assert "No data:" in analytics_html

    for report in [
        "skill-demand",
        "missing-skills",
        "applications-per-project",
        "match-score-acceptance",
    ]:
        response = client.get(
            f"/admin/analytics/export/{report}.csv"
        )
        assert response.status_code == 200
        rows = [row for row in parse_csv(response) if row]
        assert len(rows) == 1

    acceptance = client.get(
        "/admin/analytics/export/acceptance-rate.csv"
    )
    assert acceptance.status_code == 200
    rows = list(
        csv.DictReader(
            io.StringIO(acceptance.get_data(as_text=True))
        )
    )
    assert len(rows) == 1
    assert rows[0]["accepted"] == "0"
    assert rows[0]["rejected"] == "0"
    assert rows[0]["pending"] == "0"
    assert rows[0]["decided"] == "0"
    assert rows[0]["acceptance_rate"] == ""
