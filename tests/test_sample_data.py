import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from app import create_app
from app.extensions import db
from app.models import (
    Application,
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
    Project,
    Skill,
    User,
)
from app.models.associations import freelancer_skills, project_skills
from app.recommendations import score_project_for_profile

DATASET_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "sample_data.json"
)
with DATASET_PATH.open(encoding="utf-8") as _handle:
    SAMPLE_DATASET = json.load(_handle)

SAMPLE_FREELANCER_EMAILS = {
    spec["email"] for spec in SAMPLE_DATASET["freelancers"]
}
SAMPLE_CLIENT_EMAILS = {
    spec["email"] for spec in SAMPLE_DATASET["clients"]
}
SAMPLE_EMAILS = SAMPLE_FREELANCER_EMAILS | SAMPLE_CLIENT_EMAILS
DEMO_PASSWORD = "DemoPass1!"
LOAD_INPUT = f"{DEMO_PASSWORD}\n{DEMO_PASSWORD}\n"


def make_check_app(db_path):
    config = type(
        "SampleCheckConfig",
        (),
        {
            "TESTING": True,
            "SECRET_KEY": "sample-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        },
    )
    return create_app(config)


def seed_existing_records():
    python_skill = Skill(skill_name="Python", skill_type="language")
    robotics_skill = Skill(
        skill_name="Robotics", skill_type="engineering"
    )

    admin = User(
        full_name="Existing Admin",
        email="existing.admin@example.org",
        role="admin",
    )
    admin.set_password("ExistingPass1!")

    freelancer_user = User(
        full_name="Existing Freelancer",
        email="existing.freelancer@example.org",
        role="freelancer",
    )
    freelancer_user.set_password("ExistingPass1!")
    freelancer_profile = FreelancerProfile(
        user=freelancer_user,
        location="Existing City",
        bio="Existing real bio about Python projects.",
        interests="Existing interests",
        preferred_work_areas="Existing work areas",
    )
    freelancer_profile.skills = [python_skill]
    education = Education(
        profile=freelancer_profile,
        institution="Existing Institute",
        degree="B.Tech",
        field_of_study="Computer Science",
        start_year=2015,
        end_year=2019,
    )
    experience = Experience(
        profile=freelancer_profile,
        job_title="Existing Developer",
        company_name="Existing Employer",
        description="Existing work history",
    )

    client_user = User(
        full_name="Existing Client",
        email="existing.client@example.org",
        role="client",
    )
    client_user.set_password("ExistingPass1!")
    client_profile = ClientProfile(
        user=client_user,
        company_name="Existing Real Co",
        company_description="An existing company record.",
        location="Existing City",
    )
    project = Project(
        client=client_profile,
        title="Existing Project",
        description="An existing real project description.",
        status="open",
        skills=[python_skill],
    )
    application = Application(
        project=project,
        profile=freelancer_profile,
        status="accepted",
        match_score=77.7,
    )

    db.session.add_all(
        [
            python_skill,
            robotics_skill,
            admin,
            freelancer_user,
            client_user,
            education,
            experience,
            project,
            application,
        ]
    )
    db.session.commit()

    return {
        "admin_id": admin.user_id,
        "freelancer_user_id": freelancer_user.user_id,
        "client_user_id": client_user.user_id,
        "profile_id": freelancer_profile.profile_id,
        "client_id": client_profile.client_id,
        "project_id": project.project_id,
        "application_id": application.application_id,
        "python_skill_id": python_skill.skill_id,
        "robotics_skill_id": robotics_skill.skill_id,
    }


def table_counts():
    return {
        "users": db.session.scalar(select(func.count(User.user_id))),
        "freelancer_profiles": db.session.scalar(
            select(func.count(FreelancerProfile.profile_id))
        ),
        "client_profiles": db.session.scalar(
            select(func.count(ClientProfile.client_id))
        ),
        "education": db.session.scalar(
            select(func.count(Education.education_id))
        ),
        "experience": db.session.scalar(
            select(func.count(Experience.experience_id))
        ),
        "skills": db.session.scalar(select(func.count(Skill.skill_id))),
        "projects": db.session.scalar(
            select(func.count(Project.project_id))
        ),
        "applications": db.session.scalar(
            select(func.count(Application.application_id))
        ),
        "freelancer_skills": db.session.scalar(
            select(func.count()).select_from(freelancer_skills)
        ),
        "project_skills": db.session.scalar(
            select(func.count()).select_from(project_skills)
        ),
    }


@pytest.fixture(scope="module")
def loaded_sample(tmp_path_factory):
    db_path = (
        tmp_path_factory.mktemp("sample_data") / "sample.sqlite3"
    ).as_posix()
    app = make_check_app(db_path)
    with app.app_context():
        db.create_all()
        existing_ids = seed_existing_records()

    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["load-sample-data"], input=LOAD_INPUT
    )
    assert result.exit_code == 0, result.output

    yield {
        "app": app,
        "runner": runner,
        "existing_ids": existing_ids,
        "load_output": result.output,
    }

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


def test_dataset_file_is_labelled_and_has_expected_counts():
    assert SAMPLE_DATASET["is_sample_data"] is True
    assert "SAMPLE DATA" in SAMPLE_DATASET["description"]
    assert len(SAMPLE_DATASET["freelancers"]) == 40
    assert len(SAMPLE_DATASET["clients"]) == 15
    assert len(SAMPLE_DATASET["projects"]) == 60
    assert (
        sum(
            len(project["applications"])
            for project in SAMPLE_DATASET["projects"]
        )
        == 200
    )
    assert all(
        email.endswith("@example.com")
        for email in SAMPLE_EMAILS
    )
    assert "fictional" in SAMPLE_DATASET["description"].lower()


def test_load_creates_expected_sample_and_preserves_existing(
    loaded_sample,
):
    app = loaded_sample["app"]
    existing = loaded_sample["existing_ids"]
    output = loaded_sample["load_output"]
    assert "40 freelancers" in output
    assert "15 clients" in output
    assert "60 projects" in output
    assert "200 applications" in output
    assert DEMO_PASSWORD not in output

    with app.app_context():
        sample_users = db.session.scalars(
            select(User).where(User.email.in_(SAMPLE_EMAILS))
        ).all()
        assert len(sample_users) == 55
        assert {user.role for user in sample_users} == {
            "freelancer",
            "client",
        }
        assert sum(
            user.role == "freelancer" for user in sample_users
        ) == 40
        assert sum(user.role == "client" for user in sample_users) == 15
        assert all(
            user.check_password(DEMO_PASSWORD) for user in sample_users
        )
        assert all(
            not user.check_password("WrongPassword1!")
            for user in sample_users
        )

        sample_profiles = db.session.scalars(
            select(FreelancerProfile)
            .join(FreelancerProfile.user)
            .where(User.email.in_(SAMPLE_FREELANCER_EMAILS))
        ).all()
        assert len(sample_profiles) == 40
        assert all(
            "Sample data (fictional demo record)."
            in (profile.preferred_work_areas or "")
            for profile in sample_profiles
        )

        sample_clients = db.session.scalars(
            select(ClientProfile)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).all()
        assert len(sample_clients) == 15
        assert all(
            "Sample data (fictional demo record)."
            in (profile.company_description or "")
            for profile in sample_clients
        )

        sample_projects = db.session.scalars(
            select(Project)
            .join(Project.client)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).unique().all()
        assert len(sample_projects) == 60
        assert {project.status for project in sample_projects} == {
            "open",
            "closed",
        }
        assert sum(
            project.status == "open" for project in sample_projects
        ) == 42
        assert sum(
            project.status == "closed" for project in sample_projects
        ) == 18

        sample_applications = db.session.scalars(
            select(Application)
            .join(Application.project)
            .join(Project.client)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).unique().all()
        assert len(sample_applications) == 200
        assert {
            application.status
            for application in sample_applications
        } == {"pending", "accepted", "rejected"}

        education_count = db.session.scalar(
            select(func.count(Education.education_id))
            .join(Education.profile)
            .join(FreelancerProfile.user)
            .where(User.email.in_(SAMPLE_FREELANCER_EMAILS))
        )
        experience_count = db.session.scalar(
            select(func.count(Experience.experience_id))
            .join(Experience.profile)
            .join(FreelancerProfile.user)
            .where(User.email.in_(SAMPLE_FREELANCER_EMAILS))
        )
        assert education_count >= 40
        assert experience_count >= 40

        # Existing records were not changed.
        admin = db.session.get(User, existing["admin_id"])
        assert admin.full_name == "Existing Admin"
        assert admin.role == "admin"
        assert admin.check_password("ExistingPass1!")

        real_user = db.session.get(
            User, existing["freelancer_user_id"]
        )
        assert real_user.email == "existing.freelancer@example.org"
        assert real_user.role == "freelancer"

        real_client = db.session.get(
            User, existing["client_user_id"]
        )
        assert real_client.email == "existing.client@example.org"
        assert real_client.role == "client"

        real_project = db.session.get(
            Project, existing["project_id"]
        )
        assert real_project.title == "Existing Project"
        assert real_project.description == (
            "An existing real project description."
        )
        assert real_project.status == "open"

        real_application = db.session.get(
            Application, existing["application_id"]
        )
        assert real_application.match_score == pytest.approx(77.7)
        assert real_application.status == "accepted"

        python_skill = db.session.get(
            Skill, existing["python_skill_id"]
        )
        assert python_skill.skill_type == "language"
        robotics_skill = db.session.get(
            Skill, existing["robotics_skill_id"]
        )
        assert robotics_skill.skill_type == "engineering"

        sample_skill_types = db.session.scalars(
            select(Skill.skill_type).where(
                Skill.skill_name.notin_(["Python", "Robotics"])
            )
        ).all()
        assert sample_skill_types
        assert all(
            value.startswith("sample data - ")
            for value in sample_skill_types
        )


def test_sample_data_covers_domains_locations_and_varied_profiles(
    loaded_sample,
):
    app = loaded_sample["app"]
    with app.app_context():
        sample_profiles = db.session.scalars(
            select(FreelancerProfile)
            .join(FreelancerProfile.user)
            .where(User.email.in_(SAMPLE_FREELANCER_EMAILS))
            .options(
                selectinload(FreelancerProfile.skills),
                selectinload(FreelancerProfile.education),
                selectinload(FreelancerProfile.experience),
            )
        ).unique().all()
        sample_clients = db.session.scalars(
            select(ClientProfile)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).all()
        locations = {
            profile.location for profile in sample_profiles
        } | {profile.location for profile in sample_clients}
        assert any("Kerala" in location for location in locations)
        assert any("Kerala" not in location for location in locations)

        skill_names = {
            skill.skill_name
            for profile in sample_profiles
            for skill in profile.skills
        }
        for representative in [
            "Python",
            "Figma",
            "Copywriting",
            "SEO",
            "GST",
        ]:
            assert representative in skill_names

        skill_counts = {
            len(profile.skills) for profile in sample_profiles
        }
        assert len(skill_counts) >= 3

        experience_counts = {
            len(profile.experience) for profile in sample_profiles
        }
        assert len(experience_counts) >= 2

        sample_projects = db.session.scalars(
            select(Project)
            .join(Project.client)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).unique().all()
        project_skill_names = {
            skill.skill_name
            for project in sample_projects
            for skill in project.skills
        }
        for representative in [
            "Python",
            "Figma",
            "Copywriting",
            "SEO",
            "GST",
        ]:
            assert representative in project_skill_names


def test_match_scores_use_real_engine_and_span_low_to_high(
    loaded_sample,
):
    app = loaded_sample["app"]
    with app.app_context():
        sample_applications = db.session.scalars(
            select(Application)
            .join(Application.project)
            .join(Project.client)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
            .options(
                joinedload(Application.project).selectinload(
                    Project.skills
                ),
                joinedload(Application.profile).selectinload(
                    FreelancerProfile.skills
                ),
                joinedload(Application.profile).selectinload(
                    FreelancerProfile.experience
                ),
            )
        ).unique().all()
        assert len(sample_applications) == 200

        scores = []
        for application in sample_applications:
            expected = score_project_for_profile(
                application.project, application.profile
            )["score"]
            assert application.match_score == pytest.approx(expected)
            scores.append(application.match_score)

        assert min(scores) < 30
        assert max(scores) >= 75
        assert any(30 <= score < 60 for score in scores)
        assert any(60 <= score < 75 for score in scores)

        statuses = [application.status for application in sample_applications]
        assert statuses.count("pending") > 0
        assert statuses.count("accepted") > 0
        assert statuses.count("rejected") > 0


def test_demo_data_note_shows_while_loaded(loaded_sample):
    app = loaded_sample["app"]
    client = app.test_client()
    home = client.get("/")
    assert home.status_code == 200
    home_html = home.get_data(as_text=True)
    assert 'id="demo-data-note"' in home_html
    assert "Demo data" in home_html
    assert "fictional sample records" in home_html

    login_html = client.get("/login").get_data(as_text=True)
    assert 'id="demo-data-note"' in login_html


def test_second_load_is_a_no_op_and_preserves_existing(
    loaded_sample,
):
    app = loaded_sample["app"]
    runner = loaded_sample["runner"]
    existing = loaded_sample["existing_ids"]
    with app.app_context():
        before = table_counts()

    result = runner.invoke(args=["load-sample-data"])
    assert result.exit_code == 0, result.output
    assert "already loaded" in result.output
    assert "Nothing was changed" in result.output

    with app.app_context():
        after = table_counts()
        assert after == before
        assert db.session.get(User, existing["admin_id"]) is not None
        assert db.session.get(User, existing["admin_id"]).role == "admin"


def test_load_rejects_weak_password_without_changes(app):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["load-sample-data"], input="weak\nweak\n"
    )
    assert result.exit_code != 0
    assert "Password must be" in result.output
    with app.app_context():
        assert db.session.scalar(select(func.count(User.user_id))) == 0
        assert db.session.scalar(select(func.count(Skill.skill_id))) == 0
        assert db.session.scalar(select(func.count(Project.project_id))) == 0


def test_load_aborts_on_conflicting_email_without_changes(app):
    existing_email = SAMPLE_DATASET["freelancers"][0]["email"]
    with app.app_context():
        user = User(
            full_name="Real Person",
            email=existing_email,
            role="freelancer",
        )
        user.set_password("ExistingPass1!")
        db.session.add(user)
        db.session.commit()
        user_id = user.user_id

    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["load-sample-data"], input=LOAD_INPUT
    )
    assert result.exit_code != 0
    assert "conflict" in result.output

    with app.app_context():
        assert db.session.scalar(select(func.count(User.user_id))) == 1
        assert db.session.scalar(select(func.count(Skill.skill_id))) == 0
        assert db.session.scalar(select(func.count(Project.project_id))) == 0
        user = db.session.get(User, user_id)
        assert user is not None
        assert user.full_name == "Real Person"
        assert user.check_password("ExistingPass1!")

    remove_result = runner.invoke(args=["remove-sample-data"])
    assert remove_result.exit_code == 0
    assert "No sample data found" in remove_result.output
    with app.app_context():
        assert db.session.get(User, user_id) is not None


def test_remove_sample_data_removes_only_sample_records(app):
    with app.app_context():
        existing = seed_existing_records()

    runner = app.test_cli_runner()
    load_result = runner.invoke(
        args=["load-sample-data"], input=LOAD_INPUT
    )
    assert load_result.exit_code == 0, load_result.output

    with app.app_context():
        figma = db.session.scalar(
            select(Skill).where(Skill.skill_name == "Figma")
        )
        assert figma is not None
        profile = db.session.get(
            FreelancerProfile, existing["profile_id"]
        )
        profile.skills.append(figma)
        db.session.commit()

        loaded_counts = table_counts()
        assert loaded_counts["users"] == 55 + 3
        assert loaded_counts["projects"] == 61
        assert loaded_counts["applications"] == 201

    client = app.test_client()
    assert 'id="demo-data-note"' in client.get("/").get_data(
        as_text=True
    )

    remove_result = runner.invoke(args=["remove-sample-data"])
    assert remove_result.exit_code == 0, remove_result.output
    assert "Sample data removed" in remove_result.output
    assert "40 freelancers" in remove_result.output
    assert "15 clients" in remove_result.output
    assert DEMO_PASSWORD not in remove_result.output

    with app.app_context():
        sample_users = db.session.scalars(
            select(User).where(User.email.in_(SAMPLE_EMAILS))
        ).all()
        assert sample_users == []
        sample_projects = db.session.scalars(
            select(Project)
            .join(Project.client)
            .join(ClientProfile.user)
            .where(User.email.in_(SAMPLE_CLIENT_EMAILS))
        ).all()
        assert sample_projects == []
        assert db.session.scalar(
            select(func.count(Application.application_id))
        ) == 1
        assert db.session.scalar(select(func.count(User.user_id))) == 3

        admin = db.session.get(User, existing["admin_id"])
        assert admin is not None and admin.role == "admin"
        real_profile = db.session.get(
            FreelancerProfile, existing["profile_id"]
        )
        assert real_profile is not None
        assert {skill.skill_name for skill in real_profile.skills} == {
            "Python",
            "Figma",
        }
        real_project = db.session.get(
            Project, existing["project_id"]
        )
        assert real_project is not None
        assert real_project.title == "Existing Project"
        assert [skill.skill_name for skill in real_project.skills] == [
            "Python"
        ]
        real_application = db.session.get(
            Application, existing["application_id"]
        )
        assert real_application is not None
        assert real_application.match_score == pytest.approx(77.7)

        remaining_skills = {
            skill.skill_name: skill.skill_type
            for skill in db.session.scalars(select(Skill)).all()
        }
        # Python and Robotics pre-existed; Figma is still used by the
        # existing freelancer, so all three must survive.
        assert remaining_skills == {
            "Python": "language",
            "Robotics": "engineering",
            "Figma": "sample data - tool",
        }
        assert db.session.scalar(
            select(func.count()).select_from(project_skills)
        ) == 1
        assert db.session.scalar(
            select(func.count()).select_from(freelancer_skills)
        ) == 2

    assert 'id="demo-data-note"' not in client.get("/").get_data(
        as_text=True
    )

    second_remove = runner.invoke(args=["remove-sample-data"])
    assert second_remove.exit_code == 0
    assert "No sample data found" in second_remove.output
