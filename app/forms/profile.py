from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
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
from ..phone import (
    DEFAULT_PHONE_COUNTRY,
    PHONE_COUNTRY_CHOICES,
    validate_and_format_phone,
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


class PhoneFormMixin:
    phone_country = SelectField(
        "Country code",
        choices=PHONE_COUNTRY_CHOICES,
        default=DEFAULT_PHONE_COUNTRY,
    )
    phone = StringField("Phone", validators=[Optional(), Length(max=30)])

    def validate_phone_fields(self):
        self.formatted_phone = None
        if self.phone_country.errors:
            return False
        canonical, _national, error = validate_and_format_phone(
            self.phone_country.data, self.phone.data
        )
        if error:
            if error not in self.phone.errors:
                self.phone.errors.append(error)
            return False
        self.formatted_phone = canonical
        return True

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        phone_valid = self.validate_phone_fields()
        return valid and phone_valid and not self.errors


class FreelancerProfileForm(PhoneFormMixin, FlaskForm):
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
    submit = SubmitField("Save changes")


class ClientProfileForm(PhoneFormMixin, FlaskForm):
    company_name = StringField(
        "Company name", validators=[DataRequired(), Length(max=150)]
    )
    company_description = TextAreaField(
        "Company description", validators=[Optional()]
    )
    location = StringField(
        "Location", validators=[Optional(), Length(max=150)]
    )
    submit = SubmitField("Save changes")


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
    currently_working = BooleanField("I currently work here")
    submit = SubmitField("Save experience")

    def validate(self, extra_validators=None):
        if self.currently_working.data:
            # Ignore any posted end date, even an invalid one, while the
            # freelancer is currently working here.
            self.end_date.data = None
            self.end_date.process_errors = []
            self.end_date.errors = []

        valid = super().validate(extra_validators=extra_validators)
        today = date.today()

        def add_error(field, message):
            nonlocal valid
            if message not in field.errors:
                field.errors.append(message)
            valid = False

        start = self.start_date.data
        if start is None:
            if not self.start_date.errors:
                add_error(
                    self.start_date, "Start date is required."
                )
        elif start > today:
            add_error(
                self.start_date,
                "Start date cannot be later than today.",
            )

        if not self.currently_working.data:
            end = self.end_date.data
            if end is None:
                if not self.end_date.errors:
                    add_error(
                        self.end_date,
                        "End date is required unless "
                        "'I currently work here' is checked.",
                    )
            else:
                if end > today:
                    add_error(
                        self.end_date,
                        "End date cannot be later than today.",
                    )
                if start is not None and end < start:
                    add_error(
                        self.end_date,
                        "End date cannot be before start date.",
                    )

        return valid and not self.errors
