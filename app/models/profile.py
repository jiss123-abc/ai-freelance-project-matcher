from ..extensions import db
from .associations import freelancer_skills
from .base import TimestampMixin


class FreelancerProfile(TimestampMixin, db.Model):
    __tablename__ = "freelancer_profiles"

    profile_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    phone = db.Column(db.String(30))
    location = db.Column(db.String(150))
    bio = db.Column(db.Text)
    interests = db.Column(db.Text)
    preferred_work_areas = db.Column(db.Text)

    user = db.relationship("User", back_populates="freelancer_profile")
    education = db.relationship(
        "Education",
        back_populates="profile",
        cascade="all, delete-orphan",
    )
    experience = db.relationship(
        "Experience",
        back_populates="profile",
        cascade="all, delete-orphan",
    )
    skills = db.relationship(
        "Skill",
        secondary=freelancer_skills,
        back_populates="freelancer_profiles",
    )
    applications = db.relationship(
        "Application",
        back_populates="profile",
        cascade="all, delete-orphan",
    )


class ClientProfile(TimestampMixin, db.Model):
    __tablename__ = "client_profiles"

    client_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    company_name = db.Column(db.String(150), nullable=False)
    company_description = db.Column(db.Text)
    phone = db.Column(db.String(30))
    location = db.Column(db.String(150))

    user = db.relationship("User", back_populates="client_profile")
    projects = db.relationship(
        "Project",
        back_populates="client",
        cascade="all, delete-orphan",
    )


class Education(db.Model):
    __tablename__ = "education"

    education_id = db.Column(db.Integer, primary_key=True)
    profile_id = db.Column(
        db.Integer,
        db.ForeignKey("freelancer_profiles.profile_id", ondelete="CASCADE"),
        nullable=False,
    )
    institution = db.Column(db.String(150), nullable=False)
    degree = db.Column(db.String(100))
    field_of_study = db.Column(db.String(150))
    start_year = db.Column(db.Integer)
    end_year = db.Column(db.Integer)

    profile = db.relationship("FreelancerProfile", back_populates="education")


class Experience(db.Model):
    __tablename__ = "experience"

    experience_id = db.Column(db.Integer, primary_key=True)
    profile_id = db.Column(
        db.Integer,
        db.ForeignKey("freelancer_profiles.profile_id", ondelete="CASCADE"),
        nullable=False,
    )
    job_title = db.Column(db.String(150), nullable=False)
    company_name = db.Column(db.String(150))
    description = db.Column(db.Text)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)

    profile = db.relationship("FreelancerProfile", back_populates="experience")
