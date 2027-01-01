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
