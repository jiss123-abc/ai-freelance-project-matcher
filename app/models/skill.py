from ..extensions import db
from .associations import freelancer_skills, project_skills


class Skill(db.Model):
    __tablename__ = "skills"

    skill_id = db.Column(db.Integer, primary_key=True)
    skill_name = db.Column(db.String(100), nullable=False, unique=True)
    skill_type = db.Column(db.String(50))

    freelancer_profiles = db.relationship(
        "FreelancerProfile",
        secondary=freelancer_skills,
        back_populates="skills",
    )
    projects = db.relationship(
        "Project",
        secondary=project_skills,
        back_populates="skills",
    )
