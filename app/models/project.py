from ..extensions import db
from .associations import project_skills
from .base import TimestampMixin


class Project(TimestampMixin, db.Model):
    __tablename__ = "projects"

    project_id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(
        db.Integer,
        db.ForeignKey("client_profiles.client_id", ondelete="CASCADE"),
        nullable=False,
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="open")

    client = db.relationship("ClientProfile", back_populates="projects")
    skills = db.relationship(
        "Skill",
        secondary=project_skills,
        back_populates="projects",
    )
    applications = db.relationship(
        "Application",
        back_populates="project",
        cascade="all, delete-orphan",
    )
