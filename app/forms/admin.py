from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from .auth import EMAIL_VALIDATOR

ADMIN_ROLE_CHOICES = ("freelancer", "client", "admin")
ROLE_CHOICES = [
    SelectChoice("freelancer", "Freelancer"),
    SelectChoice("client", "Client"),
    SelectChoice("admin", "Admin"),
]


class UserForm(FlaskForm):
    full_name = StringField(
        "Full name", validators=[DataRequired(), Length(max=150)]
    )
    email = StringField(
        "Email",
        validators=[DataRequired(), Length(max=255), EMAIL_VALIDATOR],
    )
    role = SelectField(
        "Role",
        choices=ROLE_CHOICES,
        validators=[DataRequired()],
    )
    submit = SubmitField("Save changes")


class SkillForm(FlaskForm):
    skill_name = StringField(
        "Skill name", validators=[DataRequired(), Length(max=100)]
    )
    skill_type = StringField(
        "Skill type", validators=[Optional(), Length(max=50)]
    )
    submit = SubmitField("Save skill")
