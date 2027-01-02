from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from ..analytics import (
    REPORT_FILENAMES,
    dataframe_to_csv,
    frame_records,
    get_analytics,
    report_dataframe,
)
from ..decorators import role_required
from ..extensions import db
from ..forms import ActionForm, ProjectForm, SkillForm, UserForm
from ..forms.admin import ADMIN_ROLE_CHOICES
from ..models import (
    Application,
    ClientProfile,
    Project,
    Skill,
    User,
)

admin_bp = Blueprint("admin", __name__)


def clean_text(value):
    if value is None:
        return None
    value = value.strip()
    return value or None


def all_skills():
    return db.session.scalars(
        select(Skill).order_by(func.lower(Skill.skill_name))
    ).all()


def selected_skills(skill_ids):
    if not skill_ids:
        return []
    return db.session.scalars(
        select(Skill).where(Skill.skill_id.in_(skill_ids))
    ).all()


@admin_bp.route("/admin")
@login_required
@role_required("admin")
def dashboard():
    counts = {
        "users": db.session.scalar(
            select(func.count(User.user_id))
        ),
        "projects": db.session.scalar(
            select(func.count(Project.project_id))
        ),
        "skills": db.session.scalar(
            select(func.count(Skill.skill_id))
        ),
        "applications": db.session.scalar(
            select(func.count(Application.application_id))
        ),
    }
    return render_template("admin/dashboard.html", counts=counts)


@admin_bp.route("/admin/users")
@login_required
@role_required("admin")
def users():
    query = request.args.get("q", "").strip()
    selected_role = request.args.get("role", "").strip().lower()
    statement = select(User).order_by(
        func.lower(User.full_name), User.user_id
    )
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
            )
        )
    if selected_role in ADMIN_ROLE_CHOICES:
        statement = statement.where(User.role == selected_role)
    else:
        selected_role = ""
    user_rows = db.session.scalars(statement).all()
    return render_template(
        "admin/users.html",
        users=user_rows,
        query=query,
        selected_role=selected_role,
        role_choices=ADMIN_ROLE_CHOICES,
        action_form=ActionForm(),
    )


@admin_bp.route(
    "/admin/users/<int:user_id>/edit", methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def edit_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    form = UserForm(obj=user)

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        existing = db.session.scalar(
            select(User).where(
                func.lower(User.email) == email,
                User.user_id != user.user_id,
            )
        )
        if existing is not None:
            form.email.errors.append(
                "A user with this email already exists."
            )
        else:
            user.full_name = form.full_name.data.strip()
            user.email = email
            user.role = form.role.data
            db.session.commit()
            flash("User updated.", "success")
            return redirect(url_for("admin.users"))

    return render_template(
        "admin/user_form.html", form=form, user=user
    )


@admin_bp.route(
    "/admin/users/<int:user_id>/delete", methods=["POST"]
)
@login_required
@role_required("admin")
def delete_user(user_id):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.user_id == current_user.user_id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("admin.users"))

    db.session.delete(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("The user could not be deleted.", "danger")
        return redirect(url_for("admin.users"))
    flash("User deleted.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/admin/projects")
@login_required
@role_required("admin")
def projects():
    project_rows = db.session.scalars(
        select(Project)
        .options(
            joinedload(Project.client).joinedload(ClientProfile.user),
            selectinload(Project.skills),
            selectinload(Project.applications),
        )
        .order_by(Project.created_at.desc(), Project.project_id.desc())
    ).unique().all()
    return render_template(
        "admin/projects.html",
        projects=project_rows,
        action_form=ActionForm(),
    )


@admin_bp.route(
    "/admin/projects/<int:project_id>/edit",
    methods=["GET", "POST"],
)
@login_required
@role_required("admin")
def edit_project(project_id):
    project = db.session.get(Project, project_id)
    if project is None:
        abort(404)
    form = ProjectForm(obj=project)
    form.skills.choices = [
        (skill.skill_id, skill.skill_name) for skill in all_skills()
    ]
    if request.method == "GET":
        form.skills.data = [skill.skill_id for skill in project.skills]
    if form.validate_on_submit():
        project.title = form.title.data.strip()
        project.description = clean_text(form.description.data)
        project.skills = selected_skills(form.skills.data)
        db.session.commit()
        flash("Project updated.", "success")
        return redirect(url_for("admin.projects"))
    return render_template(
        "admin/project_form.html", form=form, project=project
    )


def set_project_status(project_id, new_status, message):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    project = db.session.get(Project, project_id)
    if project is None:
        abort(404)
    project.status = new_status
    db.session.commit()
    flash(message, "success")
    return redirect(url_for("admin.projects"))


@admin_bp.route(
    "/admin/projects/<int:project_id>/close", methods=["POST"]
)
@login_required
@role_required("admin")
def close_project(project_id):
    return set_project_status(
        project_id, "closed", "Project closed."
    )


@admin_bp.route(
    "/admin/projects/<int:project_id>/reopen", methods=["POST"]
)
@login_required
@role_required("admin")
def reopen_project(project_id):
    return set_project_status(
        project_id, "open", "Project reopened."
    )


@admin_bp.route(
    "/admin/projects/<int:project_id>/delete", methods=["POST"]
)
@login_required
@role_required("admin")
def delete_project(project_id):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    project = db.session.get(Project, project_id)
    if project is None:
        abort(404)
    db.session.delete(project)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("The project could not be deleted.", "danger")
        return redirect(url_for("admin.projects"))
    flash("Project deleted.", "success")
    return redirect(url_for("admin.projects"))


@admin_bp.route("/admin/skills")
@login_required
@role_required("admin")
def skills():
    skill_rows = db.session.scalars(
        select(Skill)
        .options(
            selectinload(Skill.projects),
            selectinload(Skill.freelancer_profiles),
        )
        .order_by(func.lower(Skill.skill_name), Skill.skill_id)
    ).all()
    return render_template(
        "admin/skills.html",
        skills=skill_rows,
        action_form=ActionForm(),
    )


def validate_unique_skill_name(form, current_skill_id=None):
    name = form.skill_name.data.strip()
    existing = db.session.scalar(
        select(Skill).where(
            func.lower(Skill.skill_name) == name.lower()
        )
    )
    if existing is not None and existing.skill_id != current_skill_id:
        form.skill_name.errors.append(
            "A skill with this name already exists."
        )
        return None
    return name


@admin_bp.route(
    "/admin/skills/new", methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def new_skill():
    form = SkillForm()
    if form.validate_on_submit():
        name = validate_unique_skill_name(form)
        if name is not None:
            skill = Skill(
                skill_name=name,
                skill_type=clean_text(form.skill_type.data),
            )
            db.session.add(skill)
            db.session.commit()
            flash("Skill added.", "success")
            return redirect(url_for("admin.skills"))
    return render_template(
        "admin/skill_form.html",
        form=form,
        heading="Add skill",
    )


@admin_bp.route(
    "/admin/skills/<int:skill_id>/edit",
    methods=["GET", "POST"],
)
@login_required
@role_required("admin")
def edit_skill(skill_id):
    skill = db.session.get(Skill, skill_id)
    if skill is None:
        abort(404)
    form = SkillForm(obj=skill)
    if form.validate_on_submit():
        name = validate_unique_skill_name(
            form, current_skill_id=skill.skill_id
        )
        if name is not None:
            skill.skill_name = name
            skill.skill_type = clean_text(form.skill_type.data)
            db.session.commit()
            flash("Skill updated.", "success")
            return redirect(url_for("admin.skills"))
    return render_template(
        "admin/skill_form.html",
        form=form,
        heading="Edit skill",
    )


@admin_bp.route(
    "/admin/skills/<int:skill_id>/delete",
    methods=["POST"],
)
@login_required
@role_required("admin")
def delete_skill(skill_id):
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    skill = db.session.get(Skill, skill_id)
    if skill is None:
        abort(404)
    db.session.delete(skill)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("The skill could not be deleted.", "danger")
        return redirect(url_for("admin.skills"))
    flash("Skill deleted.", "success")
    return redirect(url_for("admin.skills"))


@admin_bp.route("/admin/analytics")
@login_required
@role_required("admin")
def analytics():
    data = get_analytics()
    skill_demand_rows = frame_records(data["skill_demand"])
    missing_skill_rows = frame_records(data["missing_skills"])
    project_application_rows = frame_records(
        data["applications_per_project"]
    )
    match_score_rows = frame_records(
        data["match_score_by_status"]
    )
    acceptance = data["acceptance"]
    rate = acceptance["acceptance_rate"]
    acceptance_rate_percent = (
        None if rate is None else round(rate * 100, 2)
    )

    chart_data = {
        "skillDemand": {
            "labels": [
                row["skill_name"] for row in skill_demand_rows
            ],
            "values": [
                row["project_count"]
                for row in skill_demand_rows
            ],
        },
        "missingSkills": {
            "labels": [
                row["skill_name"] for row in missing_skill_rows
            ],
            "values": [
                row["missing_application_count"]
                for row in missing_skill_rows
            ],
        },
        "applicationsPerProject": {
            "labels": [
                row["project_title"]
                for row in project_application_rows
            ],
            "values": [
                row["application_count"]
                for row in project_application_rows
            ],
        },
        "acceptance": (
            {
                "labels": ["Accepted", "Rejected"],
                "values": [
                    acceptance["accepted"],
                    acceptance["rejected"],
                ],
            }
            if acceptance["decided"]
            else None
        ),
        "matchScore": {
            "labels": [
                str(row["status"]).title()
                for row in match_score_rows
            ],
            "values": [
                row["average_match_score"]
                for row in match_score_rows
            ],
        },
    }

    return render_template(
        "admin/analytics.html",
        skill_demand_rows=skill_demand_rows,
        missing_skill_rows=missing_skill_rows,
        project_application_rows=project_application_rows,
        match_score_rows=match_score_rows,
        acceptance=acceptance,
        acceptance_rate_percent=acceptance_rate_percent,
        chart_data=chart_data,
    )


@admin_bp.route("/admin/analytics/export/<report>.csv")
@login_required
@role_required("admin")
def export_analytics(report):
    if report not in REPORT_FILENAMES:
        abort(404)
    data = get_analytics()
    frame = report_dataframe(report, data)
    csv_text = dataframe_to_csv(frame)
    response = Response(
        csv_text, content_type="text/csv; charset=utf-8"
    )
    response.headers["Content-Disposition"] = (
        f'attachment; filename="{REPORT_FILENAMES[report]}"'
    )
    return response
