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

from ..decorators import role_required
from ..extensions import db
from ..forms import ActionForm, ProjectForm
from ..models import ClientProfile, Project, Skill

projects_bp = Blueprint("projects", __name__)


def clean_text(value):
    if value is None:
        return None
    value = value.strip()
    return value or None


def get_current_client_profile():
    profile = current_user.client_profile
    if profile is None:
        profile = ClientProfile(
            user_id=current_user.user_id, company_name=""
        )
        db.session.add(profile)
        db.session.commit()
    return profile


def get_owned_project(project_id, client_profile):
    project = db.session.get(Project, project_id)
    if project is None:
        abort(404)
    if project.client_id != client_profile.client_id:
        abort(403)
    return project


def populate_skill_choices(form):
    skills = db.session.scalars(
        db.select(Skill).order_by(Skill.skill_name)
    ).all()
    form.skills.choices = [
        (skill.skill_id, skill.skill_name) for skill in skills
    ]
    return skills


def selected_skills(skill_ids):
    if not skill_ids:
        return []
    return db.session.scalars(
        db.select(Skill).where(Skill.skill_id.in_(skill_ids))
    ).all()


@projects_bp.route("/projects")
@login_required
@role_required("client")
def list_projects():
    profile = get_current_client_profile()
    projects = db.session.scalars(
        db.select(Project)
        .where(Project.client_id == profile.client_id)
        .order_by(Project.created_at.desc())
    ).all()
    action_form = ActionForm()
    return render_template(
        "projects/list.html",
        projects=projects,
        action_form=action_form,
    )


@projects_bp.route("/projects/new", methods=["GET", "POST"])
@login_required
@role_required("client")
def new_project():
    profile = get_current_client_profile()
    form = ProjectForm()
    populate_skill_choices(form)

    if form.validate_on_submit():
        project = Project(
            client_id=profile.client_id,
            title=form.title.data.strip(),
            description=clean_text(form.description.data),
            status="open",
        )
        project.skills = selected_skills(form.skills.data)
        db.session.add(project)
        db.session.commit()
        flash("Project created.", "success")
        return redirect(url_for("projects.list_projects"))

    return render_template(
        "projects/form.html", form=form, heading="New project"
    )


@projects_bp.route(
    "/projects/<int:project_id>/edit", methods=["GET", "POST"]
)
@login_required
@role_required("client")
def edit_project(project_id):
    profile = get_current_client_profile()
    project = get_owned_project(project_id, profile)
    form = ProjectForm(obj=project)
    populate_skill_choices(form)

    if request.method == "GET":
        form.skills.data = [skill.skill_id for skill in project.skills]

    if form.validate_on_submit():
        project.title = form.title.data.strip()
        project.description = clean_text(form.description.data)
        project.skills = selected_skills(form.skills.data)
        db.session.commit()
        flash("Project updated.", "success")
        return redirect(url_for("projects.list_projects"))

    return render_template(
        "projects/form.html",
        form=form,
        heading="Edit project",
        project=project,
    )


@projects_bp.route(
    "/projects/<int:project_id>/close", methods=["POST"]
)
@login_required
@role_required("client")
def close_project(project_id):
    profile = get_current_client_profile()
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    project = get_owned_project(project_id, profile)
    project.status = "closed"
    db.session.commit()
    flash("Project closed.", "success")
    return redirect(url_for("projects.list_projects"))


@projects_bp.route(
    "/projects/<int:project_id>/delete", methods=["POST"]
)
@login_required
@role_required("client")
def delete_project(project_id):
    profile = get_current_client_profile()
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    project = get_owned_project(project_id, profile)
    db.session.delete(project)
    db.session.commit()
    flash("Project deleted.", "success")
    return redirect(url_for("projects.list_projects"))
