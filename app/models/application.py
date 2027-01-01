from ..extensions import db
from .base import utcnow


class Application(db.Model):
    __tablename__ = "applications"
    __table_args__ = (
        db.UniqueConstraint(
            "project_id",
            "profile_id",
            name="uq_applications_project_id_profile_id",
        ),
    )

    application_id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("projects.project_id", ondelete="CASCADE"),
        nullable=False,
    )
    profile_id = db.Column(
        db.Integer,
        db.ForeignKey("freelancer_profiles.profile_id", ondelete="CASCADE"),
        nullable=False,
    )
    status = db.Column(db.String(20), nullable=False, default="pending")
    match_score = db.Column(db.Float)
    applied_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    project = db.relationship("Project", back_populates="applications")
    profile = db.relationship("FreelancerProfile", back_populates="applications")
