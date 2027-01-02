import calendar
from datetime import date, datetime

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
from ..education_years import degree_duration_payload
from ..extensions import db
from ..forms import (
    ActionForm,
    ClientProfileForm,
    EducationForm,
    ExperienceForm,
    FreelancerProfileForm,
)
from ..models import (
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
    Skill,
)
from ..models.base import utcnow
from ..phone import populate_form_phone_from_stored
from ..suggestions import degree_fields_payload

profile_bp = Blueprint("profile", __name__)


def six_months_before(day):
    month = day.month - 6
    year = day.year
    if month <= 0:
        month += 12
        year -= 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def is_profile_outdated(updated_at, today=None):
    if updated_at is None:
        return False
    today = today or date.today()
    updated_date = (
        updated_at.date()
        if isinstance(updated_at, datetime)
        else updated_at
    )
    return updated_date < six_months_before(today)


def clean_text(value):
    if value is None:
        return None
    value = value.strip()
    return value or None


def optional_year(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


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


def get_or_create_freelancer_profile():
    profile = current_user.freelancer_profile
    if profile is None:
        profile = FreelancerProfile(user_id=current_user.user_id)
        db.session.add(profile)
        db.session.commit()
    return profile


def get_or_create_client_profile():
    profile = current_user.client_profile
    if profile is None:
        profile = ClientProfile(
            user_id=current_user.user_id, company_name=""
        )
        db.session.add(profile)
        db.session.commit()
    return profile


def get_owned_education(education_id, profile):
    education = db.session.get(Education, education_id)
    if education is None:
        abort(404)
    if education.profile_id != profile.profile_id:
        abort(403)
    return education


def render_education_form(form, heading):
    return render_template(
        "profile/education_form.html",
        form=form,
        heading=heading,
        degree_durations=degree_duration_payload(),
        degree_fields=degree_fields_payload(),
        current_year=date.today().year,
    )


def render_experience_form(form, heading):
    return render_template(
        "profile/experience_form.html",
        form=form,
        heading=heading,
        today=date.today().isoformat(),
    )


def get_owned_experience(experience_id, profile):
    experience = db.session.get(Experience, experience_id)
    if experience is None:
        abort(404)
    if experience.profile_id != profile.profile_id:
        abort(403)
    return experience


@profile_bp.route("/profile", methods=["GET", "POST"])
@login_required
@role_required("freelancer")
def freelancer_profile():
    profile = get_or_create_freelancer_profile()
    form = FreelancerProfileForm(obj=profile)
    populate_skill_choices(form)

    if request.method == "GET":
        form.skills.data = [skill.skill_id for skill in profile.skills]
        populate_form_phone_from_stored(form, profile.phone)

    if form.validate_on_submit():
        profile.phone = form.formatted_phone
        profile.location = clean_text(form.location.data)
        profile.bio = clean_text(form.bio.data)
        profile.interests = clean_text(form.interests.data)
        profile.preferred_work_areas = clean_text(
            form.preferred_work_areas.data
        )
        profile.skills = selected_skills(form.skills.data)
        profile.updated_at = utcnow()
        db.session.commit()
        flash("Profile saved", "success")
        return redirect(url_for("main.home"))

    action_form = ActionForm()
    return render_template(
        "profile/freelancer.html",
        form=form,
        profile=profile,
        education_entries=list(profile.education),
        experience_entries=list(profile.experience),
        action_form=action_form,
        profile_last_updated=profile.updated_at.strftime("%Y-%m-%d"),
        profile_needs_review=is_profile_outdated(profile.updated_at),
    )


@profile_bp.route("/profile/education/new", methods=["GET", "POST"])
@login_required
@role_required("freelancer")
def add_education():
    profile = get_or_create_freelancer_profile()
    form = EducationForm()

    if form.validate_on_submit():
        education = Education(
            profile_id=profile.profile_id,
            institution=form.institution.data.strip(),
            degree=clean_text(form.degree.data),
            field_of_study=clean_text(form.field_of_study.data),
            start_year=optional_year(form.start_year.data),
            end_year=optional_year(form.end_year.data),
        )
        db.session.add(education)
        profile.updated_at = utcnow()
        db.session.commit()
        flash("Education entry added.", "success")
        return redirect(url_for("profile.freelancer_profile"))

    return render_education_form(form, "Add education")


@profile_bp.route(
    "/profile/education/<int:education_id>/edit", methods=["GET", "POST"]
)
@login_required
@role_required("freelancer")
def edit_education(education_id):
    profile = get_or_create_freelancer_profile()
    education = get_owned_education(education_id, profile)
    form = EducationForm(
        obj=education,
        original_degree=education.degree or "",
        original_field_of_study=education.field_of_study or "",
    )

    if form.validate_on_submit():
        education.institution = form.institution.data.strip()
        education.degree = clean_text(form.degree.data)
        education.field_of_study = clean_text(form.field_of_study.data)
        education.start_year = optional_year(form.start_year.data)
        education.end_year = optional_year(form.end_year.data)
        profile.updated_at = utcnow()
        db.session.commit()
        flash("Education entry updated.", "success")
        return redirect(url_for("profile.freelancer_profile"))

    return render_education_form(form, "Edit education")


@profile_bp.route(
    "/profile/education/<int:education_id>/delete", methods=["POST"]
)
@login_required
@role_required("freelancer")
def delete_education(education_id):
    profile = get_or_create_freelancer_profile()
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    education = get_owned_education(education_id, profile)
    db.session.delete(education)
    profile.updated_at = utcnow()
    db.session.commit()
    flash("Education entry deleted.", "success")
    return redirect(url_for("profile.freelancer_profile"))


@profile_bp.route("/profile/experience/new", methods=["GET", "POST"])
@login_required
@role_required("freelancer")
def add_experience():
    profile = get_or_create_freelancer_profile()
    form = ExperienceForm()

    if form.validate_on_submit():
        experience = Experience(
            profile_id=profile.profile_id,
            job_title=form.job_title.data.strip(),
            company_name=clean_text(form.company_name.data),
            description=clean_text(form.description.data),
            start_date=form.start_date.data,
            end_date=(
                None
                if form.currently_working.data
                else form.end_date.data
            ),
        )
        db.session.add(experience)
        profile.updated_at = utcnow()
        db.session.commit()
        flash("Experience entry added.", "success")
        return redirect(url_for("profile.freelancer_profile"))

    return render_experience_form(form, "Add experience")


@profile_bp.route(
    "/profile/experience/<int:experience_id>/edit", methods=["GET", "POST"]
)
@login_required
@role_required("freelancer")
def edit_experience(experience_id):
    profile = get_or_create_freelancer_profile()
    experience = get_owned_experience(experience_id, profile)
    form = ExperienceForm(obj=experience)
    if request.method == "GET" and experience.end_date is None:
        form.currently_working.data = True

    if form.validate_on_submit():
        experience.job_title = form.job_title.data.strip()
        experience.company_name = clean_text(form.company_name.data)
        experience.description = clean_text(form.description.data)
        experience.start_date = form.start_date.data
        experience.end_date = (
            None if form.currently_working.data else form.end_date.data
        )
        profile.updated_at = utcnow()
        db.session.commit()
        flash("Experience entry updated.", "success")
        return redirect(url_for("profile.freelancer_profile"))

    return render_experience_form(form, "Edit experience")


@profile_bp.route(
    "/profile/experience/<int:experience_id>/delete", methods=["POST"]
)
@login_required
@role_required("freelancer")
def delete_experience(experience_id):
    profile = get_or_create_freelancer_profile()
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    experience = get_owned_experience(experience_id, profile)
    db.session.delete(experience)
    profile.updated_at = utcnow()
    db.session.commit()
    flash("Experience entry deleted.", "success")
    return redirect(url_for("profile.freelancer_profile"))


@profile_bp.route("/company", methods=["GET", "POST"])
@login_required
@role_required("client")
def client_profile():
    profile = get_or_create_client_profile()
    form = ClientProfileForm(obj=profile)
    if request.method == "GET":
        populate_form_phone_from_stored(form, profile.phone)

    if form.validate_on_submit():
        profile.company_name = form.company_name.data.strip()
        profile.company_description = clean_text(
            form.company_description.data
        )
        profile.phone = form.formatted_phone
        profile.location = clean_text(form.location.data)
        db.session.commit()
        flash("Profile saved", "success")
        return redirect(url_for("main.home"))

    return render_template(
        "profile/client.html", form=form, profile=profile
    )
