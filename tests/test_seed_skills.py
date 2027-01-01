from sqlalchemy import select

from app.extensions import db
from app.models import ClientProfile, Project, Skill, User

STARTER_NAMES = {
    "Python",
    "Flask",
    "JavaScript",
    "HTML",
    "CSS",
    "MySQL",
    "C",
    "C++",
    "C#",
    "Node.js",
}


def test_seed_skills_is_idempotent_and_contains_starter_names(app):
    runner = app.test_cli_runner()

    first = runner.invoke(args=["seed-skills"])
    assert first.exit_code == 0, first.output
    assert "added" in first.output

    with app.app_context():
        names = set(db.session.scalars(select(Skill.skill_name)).all())
        first_count = len(names)
    assert STARTER_NAMES <= names

    second = runner.invoke(args=["seed-skills"])
    assert second.exit_code == 0, second.output
    assert "0 added" in second.output

    with app.app_context():
        skills = db.session.scalars(select(Skill)).all()
        names_after = {skill.skill_name for skill in skills}
        assert len(skills) == first_count
        assert len(names_after) == len(skills)
        assert STARTER_NAMES <= names_after


def test_seed_skills_keeps_existing_skill_with_same_name(app):
    with app.app_context():
        db.session.add(
            Skill(skill_name="Python", skill_type="custom-type")
        )
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["seed-skills"])
    assert result.exit_code == 0, result.output

    with app.app_context():
        python_skills = db.session.scalars(
            select(Skill).where(Skill.skill_name == "Python")
        ).all()
        assert len(python_skills) == 1
        assert python_skills[0].skill_type == "custom-type"


def test_seeded_skills_are_selectable_on_profile_and_project_forms(
    app, client, user_factory, login, csrf_token
):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["seed-skills"])
    assert result.exit_code == 0, result.output

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    profile_html = client.get("/profile").get_data(as_text=True)
    assert 'type="checkbox"' in profile_html
    assert 'name="skills"' in profile_html
    assert "Python" in profile_html
    assert "Flask" in profile_html
    assert "No skills are available yet" not in profile_html

    client.post("/logout", data={"csrf_token": csrf_token(client, "/")})

    user_factory("client@example.com", role="client")
    login("client@example.com")
    new_project_html = client.get("/projects/new").get_data(as_text=True)
    assert 'type="checkbox"' in new_project_html
    assert 'name="skills"' in new_project_html
    for name in ("Python", "JavaScript", "Node.js", "C#"):
        assert name in new_project_html
    assert "No skills are available yet" not in new_project_html

    with app.app_context():
        user = db.session.scalar(
            select(User).where(User.email == "client@example.com")
        )
        profile = user.client_profile
        if profile is None:
            profile = ClientProfile(
                user_id=user.user_id, company_name="Client Co"
            )
            db.session.add(profile)
            db.session.flush()
        python_skill = db.session.scalar(
            select(Skill).where(Skill.skill_name == "Python")
        )
        project = Project(
            client_id=profile.client_id,
            title="Skill form check",
            status="open",
            skills=[python_skill],
        )
        db.session.add(project)
        db.session.commit()
        project_id = project.project_id
        python_id = python_skill.skill_id

    edit_html = client.get(
        f"/projects/{project_id}/edit"
    ).get_data(as_text=True)
    assert "Python" in edit_html
    assert f'value="{python_id}" checked' in edit_html
