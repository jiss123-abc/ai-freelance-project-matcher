from flask import Flask

from config import build_config
from .extensions import csrf, db, login_manager


def create_app(config_object=None):
    app = Flask(__name__)

    if config_object is None:
        app.config.from_mapping(build_config())
    else:
        app.config.from_object(config_object)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"

    from . import models  # noqa: F401
    from .commands import register_commands
    from .models import User
    from .routes.auth import auth_bp
    from .routes.main import main_bp

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    register_commands(app)
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)

    return app
