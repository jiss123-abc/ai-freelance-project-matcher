from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    Regexp,
    ValidationError,
)

from ..password_policy import password_policy_errors

REGISTERABLE_ROLES = ("freelancer", "client")
EMAIL_VALIDATOR = Regexp(
    r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    message="Please enter a valid email address.",
)


def validate_password_policy(form, field):
    errors = password_policy_errors(field.data)
    if errors:
        raise ValidationError(" ".join(errors))


class RegistrationForm(FlaskForm):
    full_name = StringField(
        "Full name", validators=[DataRequired(), Length(max=150)]
    )
    email = StringField(
        "Email",
        validators=[DataRequired(), Length(max=255), EMAIL_VALIDATOR],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), validate_password_policy],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    role = SelectField(
        "I am a",
        choices=[
            SelectChoice("freelancer", "Freelancer"),
            SelectChoice("client", "Client"),
        ],
        validators=[DataRequired()],
    )
    submit = SubmitField("Register")


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[DataRequired(), Length(max=255), EMAIL_VALIDATOR],
    )
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Log in")
