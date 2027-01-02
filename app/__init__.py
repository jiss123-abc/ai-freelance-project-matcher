from pathlib import Path

from flask import Flask

from config import build_config
from .extensions import csrf, db, login_manager
from .institutions import DEFAULT_INSTITUTIONS_PATH
from .places import DEFAULT_PLACES_PATH


def create_app(config_object=None):
    app = Flask(__name__)

    if config_object is None:
        app.config.from_mapping(build_config())
    else:
        app.config.from_object(config_object)

    app.config.setdefault(
        "PLACES_INDEX_PATH", str(DEFAULT_PLACES_PATH)
    )
    app.config.setdefault(
        "INSTITUTIONS_INDEX_PATH",
        str(DEFAULT_INSTITUTIONS_PATH),
    )
    app.config.setdefault(
        "STARTER_DATA_DIR",
        str(Path(app.root_path).parent / "data"),
    )

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"

    from . import models  # noqa: F401
    from .commands import register_commands
    from .models import User
    from .routes.admin import admin_bp
    from .routes.applications import applications_bp
    from .routes.auth import auth_bp
    from .routes.main import main_bp
    from .routes.profile import profile_bp
    from .routes.projects import projects_bp
    from .routes.suggestions import suggestions_bp

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    register_commands(app)
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(applications_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(suggestions_bp)

    from .sample_data import sample_data_is_loaded

    @app.context_processor
    def inject_sample_data_notice():
        return {"sample_data_loaded": sample_data_is_loaded()}

    return app
