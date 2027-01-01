from flask_wtf import FlaskForm
from wtforms import (
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, Optional


class ProjectForm(FlaskForm):
    title = StringField(
        "Title", validators=[DataRequired(), Length(max=200)]
    )
    description = TextAreaField("Description", validators=[Optional()])
    skills = SelectMultipleField(
        "Required skills", coerce=int, validators=[Optional()]
    )
    submit = SubmitField("Save project")
