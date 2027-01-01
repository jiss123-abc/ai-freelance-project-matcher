from urllib.parse import urlsplit

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import (
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..forms import LoginForm, RegistrationForm
from ..forms.auth import REGISTERABLE_ROLES
from ..models import User
from ..password_policy import PASSWORD_RULES

auth_bp = Blueprint("auth", __name__)


def is_safe_next_url(target):
    if not target:
        return False
    parts = urlsplit(target)
    return (
        not parts.scheme
        and not parts.netloc
        and target.startswith("/")
        and not target.startswith("//")
    )


def find_user_by_email(email):
    return db.session.scalar(db.select(User).where(User.email == email))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    form = RegistrationForm()
    if form.validate_on_submit():
        role = form.role.data
        if role not in REGISTERABLE_ROLES:
            form.role.errors.append("Invalid role selected.")
        else:
            email = form.email.data.strip().lower()
            if find_user_by_email(email) is not None:
                form.email.errors.append(
                    "An account with this email already exists."
                )
            else:
                user = User(
                    full_name=form.full_name.data.strip(),
                    email=email,
                    role=role,
                )
                user.set_password(form.password.data)
                db.session.add(user)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    form.email.errors.append(
                        "An account with this email already exists."
                    )
                else:
                    flash(
                        "Registration successful. Please log in.",
                        "success",
                    )
                    return redirect(url_for("auth.login"))

    return render_template(
        "auth/register.html", form=form, password_rules=PASSWORD_RULES
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = find_user_by_email(email)
        if user is not None and user.check_password(form.password.data):
            login_user(user)
            flash("You are now logged in.", "success")
            next_page = request.args.get("next")
            if is_safe_next_url(next_page):
                return redirect(next_page)
            return redirect(url_for("main.home"))
        flash("Invalid email or password.", "danger")

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.home"))
