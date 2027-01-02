import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from flask import current_app
from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from .extensions import db
from .models import (
    Application,
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
    Project,
    Skill,
    User,
)
from .models.associations import freelancer_skills, project_skills
from .recommendations import score_project_for_profile

SAMPLE_DATA_FILENAME = "sample_data.json"
SAMPLE_RECORD_MARKER = "Sample data (fictional demo record)."
SAMPLE_SKILL_TYPE_PREFIX = "sample data - "
SAMPLE_SKILL_TYPE_MAX_LENGTH = 50


class SampleDataError(Exception):
    """Raised when sample data cannot be loaded or safely removed."""


def normalize_skill_name(value):
    return " ".join(str(value or "").split()).casefold()


def sample_skill_type(base_type):
    value = f"{SAMPLE_SKILL_TYPE_PREFIX}{str(base_type or '').strip().lower()}"
    return value[:SAMPLE_SKILL_TYPE_MAX_LENGTH]


def _with_marker(text):
    base = (text or "").strip()
    if SAMPLE_RECORD_MARKER in base:
        return base
    if not base:
        return SAMPLE_RECORD_MARKER
    return f"{base}\n\n{SAMPLE_RECORD_MARKER}"


@lru_cache(maxsize=4)
def _load_dataset_from_path(path_text):
    path = Path(path_text)
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not data.get("is_sample_data"):
        raise SampleDataError(
            "The sample data file is not labelled as sample data."
        )

    freelancers = data.get("freelancers") or []
    clients = data.get("clients") or []
    projects = data.get("projects") or []
    skill_names = {
        normalize_skill_name(skill.get("name"))
        for skill in data.get("skills") or []
    }
    emails = [
        spec.get("email", "") for spec in freelancers + clients
    ]
    if any(not email for email in emails) or len(set(emails)) != len(emails):
        raise SampleDataError(
            "Sample users must have unique email addresses."
        )

    seen_projects = set()
    for project in projects:
        if project.get("client") not in {
            spec.get("email") for spec in clients
        }:
            raise SampleDataError(
                "A sample project references an unknown client."
            )
        project_key = (project.get("client"), project.get("title"))
        if project_key in seen_projects:
            raise SampleDataError(
                "Sample projects must have unique client/title pairs."
            )
        seen_projects.add(project_key)
        for skill_name in project.get("skills") or []:
            if normalize_skill_name(skill_name) not in skill_names:
                raise SampleDataError(
                    f"Unknown sample skill: {skill_name}"
                )
        for application in project.get("applications") or []:
            if application.get("freelancer") not in {
                spec.get("email") for spec in freelancers
            }:
                raise SampleDataError(
                    "A sample application references an unknown freelancer."
                )
    return data


def get_sample_dataset():
    data_dir = current_app.config.get("STARTER_DATA_DIR")
    if not data_dir:
        data_dir = Path(current_app.root_path).parent / "data"
    path = Path(data_dir) / SAMPLE_DATA_FILENAME
    return _load_dataset_from_path(str(path))


def _sample_user_roles(data):
    roles = {}
    for spec in data.get("freelancers") or []:
        roles[spec["email"]] = "freelancer"
    for spec in data.get("clients") or []:
        roles[spec["email"]] = "client"
    return roles


def sample_login_examples(limit=4):
    data = get_sample_dataset()
    emails = [
        spec["email"] for spec in (data.get("freelancers") or [])[:2]
    ] + [spec["email"] for spec in (data.get("clients") or [])[:2]]
    return emails[:limit]


def _is_marked_sample_user(user, role):
    if user is None or user.role != role:
        return False
    if role == "freelancer":
        profile = user.freelancer_profile
        return profile is not None and SAMPLE_RECORD_MARKER in (
            profile.preferred_work_areas or ""
        )
    if role == "client":
        profile = user.client_profile
        return profile is not None and SAMPLE_RECORD_MARKER in (
            profile.company_description or ""
        )
    return False


def _load_reserved_users(emails):
    if not emails:
        return []
    return db.session.scalars(
        select(User)
        .where(User.email.in_(emails))
        .options(
            selectinload(User.freelancer_profile),
            selectinload(User.client_profile),
        )
    ).all()


def sample_data_state():
    data = get_sample_dataset()
    roles = _sample_user_roles(data)
    existing = _load_reserved_users(list(roles))
    if not existing:
        return "empty"

    existing_by_email = {user.email: user for user in existing}
    all_marked = len(existing_by_email) == len(roles) and all(
        email in existing_by_email
        and _is_marked_sample_user(existing_by_email[email], role)
        for email, role in roles.items()
    )
    return "loaded" if all_marked else "conflict"


def sample_data_is_loaded():
    try:
        data = get_sample_dataset()
        roles = _sample_user_roles(data)
        existing = _load_reserved_users(list(roles))
        return any(
            _is_marked_sample_user(user, roles.get(user.email))
            for user in existing
            if user.email in roles
        )
    except SQLAlchemyError:
        db.session.rollback()
        return False
    except (OSError, ValueError, SampleDataError):
        return False


def _existing_skills_by_name():
    return {
        normalize_skill_name(skill.skill_name): skill
        for skill in db.session.scalars(select(Skill)).all()
    }


def _get_or_create_sample_skills(data):
    skills_by_key = _existing_skills_by_name()
    created = 0
    for spec in data.get("skills") or []:
        key = normalize_skill_name(spec["name"])
        if key in skills_by_key:
            continue
        skill = Skill(
            skill_name=" ".join(spec["name"].split()),
            skill_type=sample_skill_type(spec.get("type")),
        )
        db.session.add(skill)
        skills_by_key[key] = skill
        created += 1
    db.session.flush()
    return skills_by_key, created


def _build_education(spec):
    return Education(
        institution=spec["institution"],
        degree=spec.get("degree"),
        field_of_study=spec.get("field_of_study"),
        start_year=spec.get("start_year"),
        end_year=spec.get("end_year"),
    )


def _parse_optional_date(value):
    if not value:
        return None
    return date.fromisoformat(value)


def _build_experience(spec):
    return Experience(
        job_title=spec["job_title"],
        company_name=spec.get("company_name"),
        description=spec.get("description"),
        start_date=_parse_optional_date(spec.get("start_date")),
        end_date=_parse_optional_date(spec.get("end_date")),
    )


def load_sample_data(password):
    state = sample_data_state()
    if state == "loaded":
        raise SampleDataError("Sample data is already loaded.")
    if state == "conflict":
        raise SampleDataError(
            "Sample accounts conflict with existing users or sample data "
            "is partially present. No changes were made."
        )

    data = get_sample_dataset()
    try:
        skills_by_key, created_skills = _get_or_create_sample_skills(
            data
        )

        profiles_by_email = {}
        for spec in data.get("freelancers") or []:
            user = User(
                full_name=spec["full_name"],
                email=spec["email"],
                role="freelancer",
            )
            user.set_password(password)
            profile = FreelancerProfile(
                user=user,
                location=spec.get("location"),
                bio=spec.get("bio"),
                interests=spec.get("interests"),
                preferred_work_areas=_with_marker(
                    spec.get("preferred_work_areas")
                ),
            )
            profile.skills = [
                skills_by_key[normalize_skill_name(name)]
                for name in spec.get("skills") or []
            ]
            profile.education = [
                _build_education(item)
                for item in spec.get("education") or []
            ]
            profile.experience = [
                _build_experience(item)
                for item in spec.get("experience") or []
            ]
            db.session.add(user)
            profiles_by_email[spec["email"]] = profile

        client_profiles_by_email = {}
        for spec in data.get("clients") or []:
            user = User(
                full_name=spec["full_name"],
                email=spec["email"],
                role="client",
            )
            user.set_password(password)
            profile = ClientProfile(
                user=user,
                company_name=spec["company_name"],
                company_description=_with_marker(
                    spec.get("company_description")
                ),
                location=spec.get("location"),
            )
            db.session.add(user)
            client_profiles_by_email[spec["email"]] = profile

        db.session.flush()

        project_entries = []
        for spec in data.get("projects") or []:
            project = Project(
                client=client_profiles_by_email[spec["client"]],
                title=spec["title"],
                description=spec.get("description"),
                status=spec.get("status", "open"),
            )
            project.skills = [
                skills_by_key[normalize_skill_name(name)]
                for name in spec.get("skills") or []
            ]
            db.session.add(project)
            project_entries.append((spec, project))

        db.session.flush()

        applications_created = 0
        for spec, project in project_entries:
            for application_spec in spec.get("applications") or []:
                profile = profiles_by_email[
                    application_spec["freelancer"]
                ]
                match = score_project_for_profile(project, profile)
                application = Application(
                    project_id=project.project_id,
                    profile_id=profile.profile_id,
                    status=application_spec["status"],
                    match_score=match["score"],
                )
                db.session.add(application)
                applications_created += 1

        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        raise SampleDataError(
            "Could not load sample data; no changes were committed."
        ) from error
    except Exception:
        db.session.rollback()
        raise

    return {
        "freelancers": len(data.get("freelancers") or []),
        "clients": len(data.get("clients") or []),
        "projects": len(data.get("projects") or []),
        "applications": applications_created,
        "skills_created": created_skills,
    }


def _remove_unused_sample_skills(data):
    expected_types = {
        normalize_skill_name(spec["name"]): sample_skill_type(
            spec.get("type")
        )
        for spec in data.get("skills") or []
    }
    removed = 0
    for skill in db.session.scalars(select(Skill)).all():
        expected_type = expected_types.get(
            normalize_skill_name(skill.skill_name)
        )
        if expected_type is None or skill.skill_type != expected_type:
            continue
        project_refs = (
            db.session.scalar(
                select(func.count())
                .select_from(project_skills)
                .where(project_skills.c.skill_id == skill.skill_id)
            )
            or 0
        )
        profile_refs = (
            db.session.scalar(
                select(func.count())
                .select_from(freelancer_skills)
                .where(freelancer_skills.c.skill_id == skill.skill_id)
            )
            or 0
        )
        if project_refs == 0 and profile_refs == 0:
            db.session.delete(skill)
            removed += 1
    return removed


def remove_sample_data():
    data = get_sample_dataset()
    roles = _sample_user_roles(data)
    existing = _load_reserved_users(list(roles))
    sample_users = [
        user
        for user in existing
        if user.email in roles
        and _is_marked_sample_user(user, roles[user.email])
    ]

    freelancer_count = 0
    client_count = 0
    freelancer_profile_ids = []
    client_ids = []
    for user in sample_users:
        if user.role == "freelancer":
            freelancer_count += 1
            if user.freelancer_profile is not None:
                freelancer_profile_ids.append(
                    user.freelancer_profile.profile_id
                )
        elif user.role == "client":
            client_count += 1
            if user.client_profile is not None:
                client_ids.append(user.client_profile.client_id)

    project_ids = []
    if client_ids:
        project_ids = list(
            db.session.scalars(
                select(Project.project_id).where(
                    Project.client_id.in_(client_ids)
                )
            ).all()
        )

    application_count = 0
    conditions = []
    if project_ids:
        conditions.append(Application.project_id.in_(project_ids))
    if freelancer_profile_ids:
        conditions.append(
            Application.profile_id.in_(freelancer_profile_ids)
        )
    if conditions:
        application_count = (
            db.session.scalar(
                select(func.count(Application.application_id)).where(
                    or_(*conditions)
                )
            )
            or 0
        )

    removed_skills = 0
    try:
        for user in sample_users:
            db.session.delete(user)
        db.session.flush()
        removed_skills = _remove_unused_sample_skills(data)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        raise SampleDataError(
            "Could not remove sample data; no changes were committed."
        ) from error

    return {
        "found": bool(sample_users) or removed_skills > 0,
        "freelancers": freelancer_count,
        "clients": client_count,
        "projects": len(project_ids),
        "applications": application_count,
        "skills": removed_skills,
    }
