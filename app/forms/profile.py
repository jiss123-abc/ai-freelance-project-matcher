from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    HiddenField,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from ..education_years import (
    FIRST_EDUCATION_YEAR,
    validate_education_years,
)
from ..suggestions import (
    field_is_mapped,
    get_degree_fields,
    validate_degree_field,
)


def education_year_range(today=None):
    today = today or date.today()
    return tuple(
        str(year)
        for year in range(FIRST_EDUCATION_YEAR, today.year + 1)
    )


class FreelancerProfileForm(FlaskForm):
    phone = StringField("Phone", validators=[Optional(), Length(max=30)])
    location = StringField(
        "Location", validators=[Optional(), Length(max=150)]
    )
    bio = TextAreaField("Bio", validators=[Optional()])
    interests = TextAreaField("Interests", validators=[Optional()])
    preferred_work_areas = TextAreaField(
        "Preferred work areas", validators=[Optional()]
    )
    skills = SelectMultipleField(
        "Skills", coerce=int, validators=[Optional()]
    )
    submit = SubmitField("Save profile")


class ClientProfileForm(FlaskForm):
    company_name = StringField(
        "Company name", validators=[DataRequired(), Length(max=150)]
    )
    company_description = TextAreaField(
        "Company description", validators=[Optional()]
    )
    phone = StringField("Phone", validators=[Optional(), Length(max=30)])
    location = StringField(
        "Location", validators=[Optional(), Length(max=150)]
    )
    submit = SubmitField("Save company profile")


class EducationForm(FlaskForm):
    institution = StringField(
        "Institution", validators=[DataRequired(), Length(max=150)]
    )
    degree = StringField("Degree", validators=[Optional(), Length(max=100)])
    field_of_study = StringField(
        "Field of study", validators=[Optional(), Length(max=150)]
    )
    field_is_other = HiddenField()
    start_year = SelectField(
        "Start year",
        choices=[],
        validators=[Optional()],
        validate_choice=False,
    )
    end_year = SelectField(
        "End year",
        choices=[],
        validators=[Optional()],
        validate_choice=False,
    )
    submit = SubmitField("Save education")

    def __init__(self, *args, **kwargs):
        original_degree = kwargs.pop("original_degree", None)
        original_field_of_study = kwargs.pop(
            "original_field_of_study", None
        )
        super().__init__(*args, **kwargs)
        self.original_degree = original_degree
        self.original_field_of_study = original_field_of_study
        year_choices = [
            (year, year) for year in education_year_range()
        ]
        self.start_year.choices = [
            ("", "Select year")
        ] + year_choices
        self.end_year.choices = [
            ("", "Present / pursuing")
        ] + year_choices
        if self.start_year.data is None:
            self.start_year.data = ""
        if self.end_year.data is None:
            self.end_year.data = ""
        if self.field_is_other.data is None:
            self.field_is_other.data = ""
        if (
            not self.is_submitted()
            and self.degree.data
            and self.field_of_study.data
            and get_degree_fields(self.degree.data)
            and not field_is_mapped(
                self.degree.data, self.field_of_study.data
            )
        ):
            self.field_is_other.data = "1"

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        year_errors = validate_education_years(
            self.degree.data,
            self.start_year.data,
            self.end_year.data,
        )
        for field_name, messages in year_errors.items():
            field = getattr(self, field_name)
            for message in messages:
                if message not in field.errors:
                    field.errors.append(message)
                    valid = False
        field_error = validate_degree_field(
            self.degree.data,
            self.field_of_study.data,
            is_other=self.field_is_other.data,
            original_degree=self.original_degree,
            original_field_of_study=self.original_field_of_study,
        )
        if (
            field_error
            and field_error not in self.field_of_study.errors
        ):
            self.field_of_study.errors.append(field_error)
            valid = False
        return valid and not self.errors


class ExperienceForm(FlaskForm):
    job_title = StringField(
        "Job title", validators=[DataRequired(), Length(max=150)]
    )
    company_name = StringField(
        "Company name", validators=[Optional(), Length(max=150)]
    )
    description = TextAreaField("Description", validators=[Optional()])
    start_date = DateField("Start date", validators=[Optional()])
    end_date = DateField("End date", validators=[Optional()])
    submit = SubmitField("Save experience")
