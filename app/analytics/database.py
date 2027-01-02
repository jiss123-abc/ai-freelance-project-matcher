import pandas as pd
from sqlalchemy import select

from ..extensions import db
from ..models import Application, Project, Skill
from ..models.associations import freelancer_skills, project_skills


def _frame(rows, columns):
    return pd.DataFrame(
        [tuple(row) for row in rows],
        columns=columns,
    )


def load_skills_frame():
    rows = db.session.execute(
        select(
            Skill.skill_id,
            Skill.skill_name,
            Skill.skill_type,
        ).order_by(Skill.skill_id)
    ).all()
    return _frame(rows, ["skill_id", "skill_name", "skill_type"])


def load_projects_frame():
    rows = db.session.execute(
        select(
            Project.project_id,
            Project.title,
            Project.status,
        ).order_by(Project.project_id)
    ).all()
    return _frame(rows, ["project_id", "title", "status"])


def load_project_skills_frame():
    rows = db.session.execute(
        select(
            Project.project_id,
            Skill.skill_id,
            Skill.skill_name,
            Project.status.label("project_status"),
        )
        .join(
            project_skills,
            project_skills.c.project_id == Project.project_id,
        )
        .join(
            Skill,
            project_skills.c.skill_id == Skill.skill_id,
        )
        .order_by(Project.project_id, Skill.skill_id)
    ).all()
    return _frame(
        rows,
        ["project_id", "skill_id", "skill_name", "project_status"],
    )


def load_applications_frame():
    rows = db.session.execute(
        select(
            Application.application_id,
            Application.project_id,
            Application.profile_id,
            Application.status,
            Application.match_score,
        ).order_by(Application.application_id)
    ).all()
    return _frame(
        rows,
        [
            "application_id",
            "project_id",
            "profile_id",
            "status",
            "match_score",
        ],
    )


def load_freelancer_skills_frame():
    rows = db.session.execute(
        select(
            freelancer_skills.c.profile_id,
            freelancer_skills.c.skill_id,
        ).order_by(
            freelancer_skills.c.profile_id,
            freelancer_skills.c.skill_id,
        )
    ).all()
    return _frame(rows, ["profile_id", "skill_id"])


def load_analytics_inputs():
    return {
        "skills": load_skills_frame(),
        "projects": load_projects_frame(),
        "project_skills": load_project_skills_frame(),
        "applications": load_applications_frame(),
        "freelancer_skills": load_freelancer_skills_frame(),
    }
