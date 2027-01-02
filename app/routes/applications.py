import math

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from ..decorators import role_required
from ..extensions import db
from ..forms import ActionForm
from ..models import (
    Application,
    FreelancerProfile,
    Project,
    Skill,
)
from ..recommendations import (
    filter_recommendations,
    get_recommendations,
    is_open_project,
    missing_skills_for,
    score_project_for_profile,
)

applications_bp = Blueprint("applications", __name__)


def parse_skill_id(value):
    if value in (None, ""):
        return None
    try:
        skill_id = int(value)
    except (TypeError, ValueError):
        return None
    return skill_id if skill_id > 0 else None


def parse_min_score(value):
    if value in (None, ""):
        return None
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(score):
        return None
    return score


def get_owned_application(application_id):
    application = db.session.get(Application, application_id)
    if application is None:
        abort(404)
    client_profile = current_user.client_profile
    if (
        client_profile is None
        or application.project.client_id != client_profile.client_id
    ):
        abort(403)
    return application


@applications_bp.route("/recommendations")
@login_required
@role_required("freelancer")
def recommendations():
    profile = current_user.freelancer_profile
    ranked = get_recommendations(profile)

    query = request.args.get("q", "").strip()
    selected_skill_id = parse_skill_id(request.args.get("skill"))
    raw_min_score = request.args.get("min_score", "").strip()
    min_score = parse_min_score(raw_min_score)

    results = filter_recommendations(
        ranked,
        query=query,
        skill_id=selected_skill_id,
        min_score=min_score,
    )

    skills = db.session.scalars(
        select(Skill).order_by(Skill.skill_name)
    ).all()

    applied_project_ids = set()
    if profile is not None:
        applied_project_ids = set(
            db.session.scalars(
                select(Application.project_id).where(
                    Application.profile_id == profile.profile_id
                )
            ).all()
        )

    return render_template(
        "applications/recommendations.html",
        recommendations=results,
        skills=skills,
        applied_project_ids=applied_project_ids,
        query=query,
        selected_skill_id=selected_skill_id,
        min_score_value=(
            raw_min_score if min_score is not None else ""
        ),
        total_open=len(ranked),
        action_form=ActionForm(),
    )


@applications_bp.route(
    "/projects/<int:project_id>/apply", methods=["POST"]
)
@login_required
@role_required("freelancer")
def apply_to_project(project_id):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)

    project = db.session.get(Project, project_id)
    if project is None:
        abort(404)

    if not is_open_project(project):
        flash("This project is no longer open.", "warning")
        return redirect(url_for("applications.recommendations"))

    profile = current_user.freelancer_profile
    if profile is not None:
        existing = db.session.scalar(
            select(Application).where(
                Application.project_id == project.project_id,
                Application.profile_id == profile.profile_id,
            )
        )
        if existing is not None:
            flash(
                "You have already applied to this project.",
                "info",
            )
            return redirect(url_for("applications.my_applications"))
    else:
        profile = FreelancerProfile(user_id=current_user.user_id)
        db.session.add(profile)
        db.session.flush()

    match = score_project_for_profile(project, profile)
    application = Application(
        project_id=project.project_id,
        profile_id=profile.profile_id,
        status=Application.STATUS_PENDING,
        match_score=match["score"],
    )
    db.session.add(application)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(
            "You have already applied to this project.",
            "info",
        )
        return redirect(url_for("applications.my_applications"))

    flash("Application submitted.", "success")
    return redirect(url_for("applications.my_applications"))


@applications_bp.route("/applications")
@login_required
@role_required("freelancer")
def my_applications():
    profile = current_user.freelancer_profile
    applications = []
    if profile is not None:
        applications = db.session.scalars(
            select(Application)
            .where(Application.profile_id == profile.profile_id)
            .options(joinedload(Application.project))
            .order_by(
                Application.applied_at.desc(),
                Application.application_id.desc(),
            )
        ).all()

    return render_template(
        "applications/list.html",
        applications=applications,
    )


@applications_bp.route("/projects/<int:project_id>/applicants")
@login_required
@role_required("client")
def project_applicants(project_id):
    client_profile = current_user.client_profile
    project = db.session.scalar(
        select(Project)
        .where(Project.project_id == project_id)
        .options(selectinload(Project.skills))
    )
    if project is None:
        abort(404)
    if (
        client_profile is None
        or project.client_id != client_profile.client_id
    ):
        abort(403)

    applications = db.session.scalars(
        select(Application)
        .where(Application.project_id == project.project_id)
        .options(
            joinedload(Application.profile).joinedload(
                FreelancerProfile.user
            ),
            joinedload(Application.profile).selectinload(
                FreelancerProfile.skills
            ),
        )
        .order_by(
            Application.match_score.desc(),
            Application.applied_at.asc(),
            Application.application_id.asc(),
        )
    ).all()

    applicant_rows = [
        {
            "application": application,
            "missing_skills": missing_skills_for(
                project, application.profile
            ),
        }
        for application in applications
    ]
    return render_template(
        "projects/applicants.html",
        project=project,
        applicant_rows=applicant_rows,
        action_form=ActionForm(),
    )


def update_application_status(application_id, new_status, message):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)

    application = get_owned_application(application_id)
    project_id = application.project_id
    if not application.is_pending:
        flash(
            "Only pending applications can be changed.",
            "warning",
        )
        return redirect(
            url_for(
                "applications.project_applicants",
                project_id=project_id,
            )
        )

    application.status = new_status
    db.session.commit()
    flash(message, "success")
    return redirect(
        url_for(
            "applications.project_applicants",
            project_id=project_id,
        )
    )


@applications_bp.route(
    "/applications/<int:application_id>/accept", methods=["POST"]
)
@login_required
@role_required("client")
def accept_application(application_id):
    return update_application_status(
        application_id,
        Application.STATUS_ACCEPTED,
        "Application accepted.",
    )


@applications_bp.route(
    "/applications/<int:application_id>/reject", methods=["POST"]
)
@login_required
@role_required("client")
def reject_application(application_id):
    return update_application_status(
        application_id,
        Application.STATUS_REJECTED,
        "Application rejected.",
    )
