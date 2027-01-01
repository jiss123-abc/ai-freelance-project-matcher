import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Application,
    ClientProfile,
    FreelancerProfile,
    Project,
    Skill,
    User,
)

EXPECTED_COLUMNS = {
    "users": {
        "user_id",
        "full_name",
        "email",
        "password_hash",
        "role",
        "created_at",
        "updated_at",
    },
    "freelancer_profiles": {
        "profile_id",
        "user_id",
        "phone",
        "location",
        "bio",
        "interests",
        "preferred_work_areas",
        "created_at",
        "updated_at",
    },
    "client_profiles": {
        "client_id",
        "user_id",
        "company_name",
        "company_description",
        "phone",
        "location",
        "created_at",
        "updated_at",
    },
    "education": {
        "education_id",
        "profile_id",
        "institution",
        "degree",
        "field_of_study",
        "start_year",
        "end_year",
    },
    "experience": {
        "experience_id",
        "profile_id",
        "job_title",
        "company_name",
        "description",
        "start_date",
        "end_date",
    },
    "skills": {"skill_id", "skill_name", "skill_type"},
    "freelancer_skills": {"profile_id", "skill_id"},
    "projects": {
        "project_id",
        "client_id",
        "title",
        "description",
        "status",
        "created_at",
        "updated_at",
    },
    "project_skills": {"project_id", "skill_id"},
    "applications": {
        "application_id",
        "project_id",
        "profile_id",
        "status",
        "match_score",
        "applied_at",
        "updated_at",
    },
}


@pytest.fixture
def db_app(app):
    with app.app_context():
        yield app


def add_user(email="user@example.com", role="freelancer"):
    user = User(
        full_name="Test User",
        email=email,
        password_hash="hash",
        role=role,
    )
    db.session.add(user)
    db.session.commit()
    return user


def add_project(client, title="Test project"):
    project = Project(client_id=client.client_id, title=title, status="open")
    db.session.add(project)
    db.session.commit()
    return project


def assert_unique_violation():
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_schema_tables_and_columns(db_app):
    inspector = inspect(db.engine)
    actual_tables = set(inspector.get_table_names())
    assert set(EXPECTED_COLUMNS) <= actual_tables

    for table_name, expected_columns in EXPECTED_COLUMNS.items():
        actual_columns = {col["name"] for col in inspector.get_columns(table_name)}
        assert actual_columns == expected_columns


def test_user_email_must_be_unique(db_app):
    add_user(email="duplicate@example.com")
    db.session.add(
        User(
            full_name="Another User",
            email="duplicate@example.com",
            password_hash="hash",
            role="client",
        )
    )
    assert_unique_violation()


def test_skill_name_must_be_unique(db_app):
    db.session.add(Skill(skill_name="Python", skill_type="language"))
    db.session.commit()

    db.session.add(Skill(skill_name="Python", skill_type="language"))
    assert_unique_violation()


def test_freelancer_profile_user_id_must_be_unique(db_app):
    user = add_user()
    db.session.add(FreelancerProfile(user_id=user.user_id, location="One"))
    db.session.commit()

    db.session.add(FreelancerProfile(user_id=user.user_id, location="Two"))
    assert_unique_violation()


def test_client_profile_user_id_must_be_unique(db_app):
    user = add_user(email="client@example.com", role="client")
    db.session.add(
        ClientProfile(user_id=user.user_id, company_name="Company One")
    )
    db.session.commit()

    db.session.add(
        ClientProfile(user_id=user.user_id, company_name="Company Two")
    )
    assert_unique_violation()


def test_application_is_unique_per_project_and_freelancer(db_app):
    freelancer_user = add_user(email="freelancer@example.com")
    client_user = add_user(email="client@example.com", role="client")

    profile = FreelancerProfile(user_id=freelancer_user.user_id)
    client = ClientProfile(
        user_id=client_user.user_id, company_name="Client Co"
    )
    db.session.add_all([profile, client])
    db.session.commit()

    project = add_project(client)
    db.session.add(
        Application(
            project_id=project.project_id,
            profile_id=profile.profile_id,
            status="pending",
            match_score=75.0,
        )
    )
    db.session.commit()

    db.session.add(
        Application(
            project_id=project.project_id,
            profile_id=profile.profile_id,
            status="pending",
            match_score=80.0,
        )
    )
    assert_unique_violation()


def test_init_db_command_creates_tables(app_factory):
    app = app_factory("cli.sqlite3")

    result = app.test_cli_runner().invoke(args=["init-db"])

    assert result.exit_code == 0, result.output
    with app.app_context():
        tables = set(inspect(db.engine).get_table_names())
        assert set(EXPECTED_COLUMNS) <= tables
