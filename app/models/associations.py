from ..extensions import db

freelancer_skills = db.Table(
    "freelancer_skills",
    db.Column(
        "profile_id",
        db.Integer,
        db.ForeignKey("freelancer_profiles.profile_id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
    db.Column(
        "skill_id",
        db.Integer,
        db.ForeignKey("skills.skill_id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
)

project_skills = db.Table(
    "project_skills",
    db.Column(
        "project_id",
        db.Integer,
        db.ForeignKey("projects.project_id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
    db.Column(
        "skill_id",
        db.Integer,
        db.ForeignKey("skills.skill_id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
)
