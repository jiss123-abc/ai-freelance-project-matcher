import click

from .extensions import db
from .password_policy import password_policy_errors


def register_commands(app):
    @app.cli.command("init-db")
    def init_db():
        """Create all database tables."""
        from . import models  # noqa: F401

        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    def create_admin():
        """Create an administrator account."""
        from .models import User

        full_name = click.prompt("Full name").strip()
        if not full_name:
            raise click.ClickException("Full name is required.")

        email = click.prompt("Email").strip().lower()
        if db.session.scalar(db.select(User).where(User.email == email)):
            raise click.ClickException(
                "A user with this email already exists."
            )

        password = click.prompt(
            "Password", hide_input=True, confirmation_prompt=True
        )
        errors = password_policy_errors(password)
        if errors:
            raise click.ClickException(" ".join(errors))

        user = User(full_name=full_name, email=email, role="admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin user created for {email}.")

    @app.cli.command("seed-skills")
    def seed_skills():
        """Seed the starter skill list without creating duplicates."""
        from .models import Skill

        starter_skills = [
            ("Python", "language"),
            ("Flask", "framework"),
            ("JavaScript", "language"),
            ("HTML", "markup"),
            ("CSS", "styling"),
            ("MySQL", "database"),
            ("C", "language"),
            ("C++", "language"),
            ("C#", "language"),
            ("Node.js", "runtime"),
            ("SQL", "database"),
            ("Git", "tool"),
        ]

        existing_names = {
            name.lower()
            for name in db.session.scalars(
                db.select(Skill.skill_name)
            ).all()
        }
        added = 0
        for name, skill_type in starter_skills:
            if name.lower() in existing_names:
                continue
            db.session.add(Skill(skill_name=name, skill_type=skill_type))
            existing_names.add(name.lower())
            added += 1

        if added:
            db.session.commit()

        skipped = len(starter_skills) - added
        click.echo(
            f"Seeded skills: {added} added, {skipped} already existed."
        )
