from urllib.parse import urlencode

from sqlalchemy import func, select

from app.extensions import db
from app.models import (
    Application,
    ClientProfile,
    Experience,
    FreelancerProfile,
    Project,
    Skill,
    User,
)


def add_skills(app, *names):
    with app.app_context():
        ids = {}
        for name in names:
            skill = db.session.scalar(
                select(Skill).where(Skill.skill_name == name)
            )
            if skill is None:
                skill = Skill(skill_name=name, skill_type="test")
                db.session.add(skill)
                db.session.flush()
            ids[name] = skill.skill_id
        db.session.commit()
        return ids


def create_client_project(
    app,
    client_email,
    title,
    description="",
    skill_names=(),
    status="open",
):
    with app.app_context():
        user = db.session.scalar(
            select(User).where(User.email == client_email)
        )
        assert user is not None
        profile = user.client_profile
        if profile is None:
            profile = ClientProfile(
                user_id=user.user_id, company_name="Client Co"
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


def create_freelancer_profile(
    app,
    email,
    skill_names=(),
    bio="",
    interests="",
    experience=(),
):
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
        profile.bio = bio or None
        profile.interests = interests or None
        if skill_names:
            profile.skills = db.session.scalars(
                select(Skill).where(Skill.skill_name.in_(skill_names))
            ).all()
        for item in experience:
            profile.experience.append(Experience(**item))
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


def application_count(app, **filters):
    with app.app_context():
        statement = select(func.count(Application.application_id))
        for column_name, value in filters.items():
            statement = statement.where(
                getattr(Application, column_name) == value
            )
        return db.session.scalar(statement)


def get_application(app, application_id):
    with app.app_context():
        application = db.session.get(Application, application_id)
        assert application is not None
        return application.status, application.match_score


def test_recommendations_rank_open_projects_with_scores_and_missing_skills(
    app, client, user_factory, login
):
    add_skills(app, "Python", "SQL")
    user_factory("freelancer@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    create_freelancer_profile(
        app,
        "freelancer@example.com",
        skill_names=["Python"],
        bio="Python and SQL reporting project",
    )
    best_id = create_client_project(
        app,
        "client@example.com",
        title="Python and SQL reporting project",
        skill_names=["Python", "SQL"],
    )
    lower_id = create_client_project(
        app,
        "client@example.com",
        title="Bookkeeping ledger",
        description="Monthly accounts",
        skill_names=["SQL"],
    )
    closed_id = create_client_project(
        app,
        "client@example.com",
        title="Closed Python project",
        skill_names=["Python"],
        status="closed",
    )

    login("freelancer@example.com")
    response = client.get("/recommendations")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert "Python and SQL reporting project" in html
    assert "Bookkeeping ledger" in html
    assert "Closed Python project" not in html
    assert "65.00 / 100" in html
    assert 'text-bg-warning">SQL</span>' in html
    assert html.index("Python and SQL reporting project") < html.index(
        "Bookkeeping ledger"
    )
    assert f'/projects/{best_id}/apply' in html
    assert f'/projects/{lower_id}/apply' in html
    assert f'/projects/{closed_id}/apply' not in html


def test_recommendation_search_and_filters(
    app, client, user_factory, login
):
    skills = add_skills(app, "Python", "SQL", "Flask")
    user_factory("freelancer@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    create_freelancer_profile(
        app,
        "freelancer@example.com",
        skill_names=["Python"],
        bio="Python API Build a Python API",
    )
    create_client_project(
        app,
        "client@example.com",
        title="Python API",
        description="Build a Python API",
        skill_names=["Python"],
    )
    create_client_project(
        app,
        "client@example.com",
        title="SQL Reporting",
        description="Create SQL reports",
        skill_names=["SQL"],
    )
    create_client_project(
        app,
        "client@example.com",
        title="Flask dashboard",
        description="Build Flask dashboard",
        skill_names=["Flask"],
    )
    login("freelancer@example.com")

    def search(params):
        response = client.get(
            "/recommendations?" + urlencode(params)
        )
        assert response.status_code == 200
        return response.get_data(as_text=True)

    sql_results = search({"q": "sql"})
    assert "SQL Reporting" in sql_results
    assert "Python API" not in sql_results
    assert "Flask dashboard" not in sql_results

    multiword = search({"q": "SQL reports"})
    assert "SQL Reporting" in multiword
    assert "Python API" not in multiword

    skill_results = search({"skill": skills["Python"]})
    assert "Python API" in skill_results
    assert "SQL Reporting" not in skill_results

    score_results = search({"min_score": "50"})
    assert "Python API" in score_results
    assert "SQL Reporting" not in score_results
    assert "Flask dashboard" not in score_results

    combined = search(
        {"q": "SQL", "skill": skills["SQL"]}
    )
    assert "SQL Reporting" in combined
    assert "Python API" not in combined

    excluded = search({"q": "SQL", "min_score": "50"})
    assert "No open projects match your search and filters." in excluded
    assert "SQL Reporting" not in excluded

    invalid = search(
        {"skill": "not-a-number", "min_score": "not-a-number"}
    )
    assert "Python API" in invalid
    assert "SQL Reporting" in invalid
    assert "Flask dashboard" in invalid


def test_apply_saves_server_score_and_application_is_visible(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python", "SQL")
    user_factory("freelancer@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    profile_id = create_freelancer_profile(
        app,
        "freelancer@example.com",
        skill_names=["Python"],
        bio="Python and SQL reporting project",
    )
    project_id = create_client_project(
        app,
        "client@example.com",
        title="Python and SQL reporting project",
        skill_names=["Python", "SQL"],
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/recommendations")

    response = client.post(
        f"/projects/{project_id}/apply",
        data={
            "csrf_token": token,
            "match_score": "100",
            "profile_id": "999999",
            "status": "accepted",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/applications")

    with app.app_context():
        application = db.session.scalar(
            select(Application).where(
                Application.project_id == project_id
            )
        )
        assert application is not None
        assert application.profile_id == profile_id
        assert application.status == "pending"
        assert application.match_score == 65.0

    page = client.get("/applications").get_data(as_text=True)
    assert "Python and SQL reporting project" in page
    assert "Pending" in page
    assert "65.00 / 100" in page

    recommendations = client.get(
        "/recommendations"
    ).get_data(as_text=True)
    assert "Applied" in recommendations
    assert f'/projects/{project_id}/apply' not in recommendations


def test_apply_once_closed_blocked_and_csrf_required(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python")
    user_factory("freelancer@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    create_freelancer_profile(
        app, "freelancer@example.com", skill_names=["Python"]
    )
    open_id = create_client_project(
        app,
        "client@example.com",
        title="Open Python project",
        skill_names=["Python"],
    )
    closed_id = create_client_project(
        app,
        "client@example.com",
        title="Closed Python project",
        skill_names=["Python"],
        status="closed",
    )
    login("freelancer@example.com")

    missing_csrf = client.post(
        f"/projects/{open_id}/apply", data={}
    )
    assert missing_csrf.status_code == 400
    assert application_count(app) == 0

    assert client.get(f"/projects/{open_id}/apply").status_code == 405

    token = csrf_token(client, "/recommendations")
    first = client.post(
        f"/projects/{open_id}/apply",
        data={"csrf_token": token},
    )
    assert first.status_code == 302
    assert application_count(app, project_id=open_id) == 1

    duplicate = client.post(
        f"/projects/{open_id}/apply",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert duplicate.status_code == 200
    assert "already applied" in duplicate.get_data(as_text=True)
    assert application_count(app, project_id=open_id) == 1

    closed = client.post(
        f"/projects/{closed_id}/apply",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert closed.status_code == 200
    assert "no longer open" in closed.get_data(as_text=True)
    assert application_count(app, project_id=closed_id) == 0

    with app.app_context():
        application_id = db.session.scalar(
            select(Application.application_id).where(
                Application.project_id == open_id
            )
        )
    status, _ = get_application(app, application_id)
    assert status == "pending"


def test_my_applications_shows_only_own_statuses(
    app, client, user_factory, login
):
    add_skills(app, "Python")
    user_factory("f1@example.com", role="freelancer")
    user_factory("f2@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    first_profile = create_freelancer_profile(
        app, "f1@example.com", skill_names=["Python"]
    )
    second_profile = create_freelancer_profile(
        app, "f2@example.com", skill_names=["Python"]
    )
    first_project = create_client_project(
        app, "client@example.com", title="First freelancer project"
    )
    second_project = create_client_project(
        app, "client@example.com", title="Second freelancer project"
    )
    create_application(
        app,
        first_project,
        first_profile,
        status="accepted",
        score=80.0,
    )
    create_application(
        app,
        second_project,
        second_profile,
        status="rejected",
        score=55.0,
    )
    login("f2@example.com")

    html = client.get("/applications").get_data(as_text=True)
    assert "Second freelancer project" in html
    assert "Rejected" in html
    assert "55.00 / 100" in html
    assert "First freelancer project" not in html
    assert "Accepted" not in html


def test_client_reviews_only_own_project_applicants(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python", "SQL")
    user_factory("owner@example.com", role="client")
    user_factory("other@example.com", role="client")
    user_factory(
        "low@example.com",
        role="freelancer",
        full_name="Low Applicant",
    )
    user_factory(
        "high@example.com",
        role="freelancer",
        full_name="High Applicant",
    )
    low_profile = create_freelancer_profile(
        app, "low@example.com", skill_names=["Python"]
    )
    high_profile = create_freelancer_profile(
        app,
        "high@example.com",
        skill_names=["Python", "SQL"],
    )
    project_id = create_client_project(
        app,
        "owner@example.com",
        title="Owned project",
        skill_names=["Python", "SQL"],
    )
    other_project_id = create_client_project(
        app,
        "other@example.com",
        title="Other project",
    )
    low_app = create_application(
        app, project_id, low_profile, score=40.0
    )
    create_application(
        app, project_id, high_profile, score=90.0
    )

    login("owner@example.com")
    response = client.get(
        f"/projects/{project_id}/applicants"
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "High Applicant" in html
    assert "Low Applicant" in html
    assert "high@example.com" in html
    assert "low@example.com" in html
    assert "90.00 / 100" in html
    assert "40.00 / 100" in html
    assert "SQL" in html
    assert html.index("High Applicant") < html.index("Low Applicant")
    assert f"/applications/{low_app}/accept" in html
    assert f"/applications/{low_app}/reject" in html
    assert (
        f"/projects/{project_id}/applicants"
        in client.get("/projects").get_data(as_text=True)
    )

    assert (
        client.get(
            f"/projects/{other_project_id}/applicants"
        ).status_code
        == 403
    )
    assert client.get("/projects/999999/applicants").status_code == 404

    logout_token = csrf_token(client, "/projects")
    client.post(
        "/logout", data={"csrf_token": logout_token}
    )
    login("other@example.com")
    other_token = csrf_token(client, "/projects")

    assert (
        client.get(
            f"/projects/{project_id}/applicants"
        ).status_code
        == 403
    )
    accept = client.post(
        f"/applications/{low_app}/accept",
        data={"csrf_token": other_token},
    )
    reject = client.post(
        f"/applications/{low_app}/reject",
        data={"csrf_token": other_token},
    )
    assert accept.status_code == 403
    assert reject.status_code == 403
    assert get_application(app, low_app)[0] == "pending"


def test_accept_reject_only_pending_and_require_csrf(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python")
    user_factory("client@example.com", role="client")
    project_id = create_client_project(
        app, "client@example.com", title="Decision project"
    )
    application_ids = {}
    for name, status in [
        ("accept", "pending"),
        ("reject", "pending"),
        ("accepted", "accepted"),
        ("rejected", "rejected"),
    ]:
        email = f"{name}@example.com"
        user_factory(email, role="freelancer")
        profile_id = create_freelancer_profile(app, email)
        application_ids[name] = create_application(
            app, project_id, profile_id, status=status, score=60.0
        )

    login("client@example.com")
    token = csrf_token(
        client, f"/projects/{project_id}/applicants"
    )

    accept_id = application_ids["accept"]
    reject_id = application_ids["reject"]
    accepted_id = application_ids["accepted"]
    rejected_id = application_ids["rejected"]

    no_csrf_accept = client.post(
        f"/applications/{accept_id}/accept", data={}
    )
    assert no_csrf_accept.status_code == 400
    assert get_application(app, accept_id)[0] == "pending"

    accepted = client.post(
        f"/applications/{accept_id}/accept",
        data={"csrf_token": token},
    )
    assert accepted.status_code == 302
    assert get_application(app, accept_id)[0] == "accepted"

    reopen = client.post(
        f"/applications/{accept_id}/reject",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert reopen.status_code == 200
    assert "Only pending applications can be changed." in reopen.get_data(
        as_text=True
    )
    assert get_application(app, accept_id)[0] == "accepted"

    no_csrf_reject = client.post(
        f"/applications/{reject_id}/reject", data={}
    )
    assert no_csrf_reject.status_code == 400
    assert get_application(app, reject_id)[0] == "pending"

    rejected = client.post(
        f"/applications/{reject_id}/reject",
        data={"csrf_token": token},
    )
    assert rejected.status_code == 302
    assert get_application(app, reject_id)[0] == "rejected"

    flip_rejected = client.post(
        f"/applications/{reject_id}/accept",
        data={"csrf_token": token},
    )
    assert flip_rejected.status_code == 302
    assert get_application(app, reject_id)[0] == "rejected"

    flip_accepted = client.post(
        f"/applications/{accepted_id}/reject",
        data={"csrf_token": token},
    )
    assert flip_accepted.status_code == 302
    assert get_application(app, accepted_id)[0] == "accepted"


def test_freelancer_and_admin_cannot_use_application_roles_wrongly(
    app, client, user_factory, login, csrf_token
):
    add_skills(app, "Python")
    user_factory("client@example.com", role="client")
    user_factory("freelancer@example.com", role="freelancer")
    user_factory("admin@example.com", role="admin")
    profile_id = create_freelancer_profile(
        app, "freelancer@example.com", skill_names=["Python"]
    )
    project_id = create_client_project(
        app,
        "client@example.com",
        title="Role check project",
        skill_names=["Python"],
    )
    application_id = create_application(
        app, project_id, profile_id
    )

    assert client.get("/recommendations").status_code == 302
    assert client.get("/applications").status_code == 302

    login("client@example.com")
    client_token = csrf_token(client, "/projects")
    assert client.get("/recommendations").status_code == 403
    assert client.get("/applications").status_code == 403
    assert (
        client.post(
            f"/projects/{project_id}/apply",
            data={"csrf_token": client_token},
        ).status_code
        == 403
    )
    assert application_count(app, project_id=project_id) == 1

    client.post(
        "/logout", data={"csrf_token": client_token}
    )
    login("freelancer@example.com")
    freelancer_token = csrf_token(client, "/recommendations")
    assert (
        client.get(
            f"/projects/{project_id}/applicants"
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/applications/{application_id}/accept",
            data={"csrf_token": freelancer_token},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/applications/{application_id}/reject",
            data={"csrf_token": freelancer_token},
        ).status_code
        == 403
    )
    assert get_application(app, application_id)[0] == "pending"

    client.post(
        "/logout", data={"csrf_token": freelancer_token}
    )
    login("admin@example.com")
    admin_token = csrf_token(client, "/")
    assert client.get("/recommendations").status_code == 403
    assert client.get("/applications").status_code == 403
    assert (
        client.get(
            f"/projects/{project_id}/applicants"
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/applications/{application_id}/accept",
            data={"csrf_token": admin_token},
        ).status_code
        == 403
    )
    assert get_application(app, application_id)[0] == "pending"


def test_home_navbar_links_mobile_collapse_and_health_link_removed(
    app, client, user_factory, login, csrf_token
):
    html = client.get("/").get_data(as_text=True)
    assert "/health/db" not in html
    assert "Check database health" not in html
    assert 'href="/recommendations"' in html
    assert 'href="/projects"' in html
    assert "Find projects" in html
    assert "Manage projects" in html
    assert "Admin sign in" in html
    assert 'class="navbar-toggler"' in html
    assert 'data-bs-toggle="collapse"' in html
    assert 'data-bs-target="#mainNavbar"' in html
    assert 'id="mainNavbar"' in html
    assert 'class="collapse navbar-collapse"' in html
    assert client.get("/health/db").status_code == 200

    user_factory("freelancer@example.com", role="freelancer")
    user_factory("client@example.com", role="client")
    user_factory("admin@example.com", role="admin")

    login("freelancer@example.com")
    freelancer_html = client.get("/").get_data(as_text=True)
    assert 'href="/recommendations"' in freelancer_html
    assert 'href="/applications"' in freelancer_html
    assert 'href="/profile"' in freelancer_html
    assert ">Recommendations</a>" in freelancer_html
    assert ">My Applications</a>" in freelancer_html
    assert ">My Profile</a>" in freelancer_html

    logout_token = csrf_token(client, "/")
    client.post("/logout", data={"csrf_token": logout_token})
    login("client@example.com")
    client_html = client.get("/").get_data(as_text=True)
    assert 'href="/projects"' in client_html
    assert 'href="/company"' in client_html
    assert ">My Projects</a>" in client_html
    assert ">Company Profile</a>" in client_html

    logout_token = csrf_token(client, "/")
    client.post("/logout", data={"csrf_token": logout_token})
    login("admin@example.com")
    admin_html = client.get("/").get_data(as_text=True)
    assert '<a class="nav-link" href="/">Home</a>' in admin_html
    assert "Admin home" in admin_html
    assert 'href="/recommendations"' in admin_html
