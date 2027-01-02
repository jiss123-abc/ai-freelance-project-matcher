from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from .extensions import db
from .matching import (
    build_freelancer_text,
    build_project_text,
    normalize_skill_name,
    recommend_open_projects,
    score_match,
)
from .models import Project


def is_open_project(project):
    return str(project.status or "").strip().casefold() == "open"


def build_project_payload(project):
    return {
        "project_id": project.project_id,
        "title": project.title or "",
        "description": project.description or "",
        "status": project.status or "",
        "skills": [skill.skill_name for skill in project.skills],
    }


def build_freelancer_payload(profile):
    if profile is None:
        return {
            "skills": [],
            "bio": "",
            "interests": "",
            "experience": [],
        }

    experience = sorted(
        profile.experience,
        key=lambda item: item.experience_id or 0,
    )
    return {
        "skills": [skill.skill_name for skill in profile.skills],
        "bio": profile.bio or "",
        "interests": profile.interests or "",
        "experience": [
            {
                "job_title": item.job_title or "",
                "company_name": item.company_name or "",
                "description": item.description or "",
            }
            for item in experience
        ],
    }


def get_open_projects():
    return db.session.scalars(
        select(Project)
        .where(func.trim(func.lower(Project.status)) == "open")
        .options(
            selectinload(Project.skills),
            joinedload(Project.client),
        )
        .order_by(Project.project_id.asc())
    ).unique().all()


def get_recommendations(profile):
    projects = get_open_projects()
    payloads = [build_project_payload(project) for project in projects]
    freelancer_payload = build_freelancer_payload(profile)
    ranked = recommend_open_projects(payloads, freelancer_payload)

    projects_by_id = {
        project.project_id: project for project in projects
    }
    recommendations = []
    for item in ranked:
        project = projects_by_id.get(item.get("project_id"))
        if project is None:
            continue
        recommendation = dict(item)
        recommendation["project"] = project
        recommendations.append(recommendation)
    return recommendations


def filter_recommendations(
    recommendations,
    query="",
    skill_id=None,
    min_score=None,
):
    terms = [
        term.casefold() for term in (query or "").split() if term
    ]
    filtered = []
    for item in recommendations:
        project = item["project"]
        searchable = " ".join(
            (project.title or "", project.description or "")
        ).casefold()
        if any(term not in searchable for term in terms):
            continue
        if skill_id is not None and not any(
            skill.skill_id == skill_id for skill in project.skills
        ):
            continue
        if min_score is not None and item["score"] < min_score:
            continue
        filtered.append(item)
    return filtered


def score_project_for_profile(project, profile):
    project_payload = build_project_payload(project)
    freelancer_payload = build_freelancer_payload(profile)
    return score_match(
        project_payload["skills"],
        freelancer_payload["skills"],
        build_project_text(project_payload),
        build_freelancer_text(freelancer_payload),
    )


def missing_skills_for(project, profile):
    owned = set()
    if profile is not None:
        owned = {
            normalize_skill_name(skill.skill_name)
            for skill in profile.skills
        }
    return [
        skill.skill_name
        for skill in project.skills
        if normalize_skill_name(skill.skill_name) not in owned
    ]
