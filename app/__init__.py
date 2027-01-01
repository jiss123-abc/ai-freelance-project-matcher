from flask import Flask

from config import build_config
from .extensions import db


def create_app(config_object=None):
    app = Flask(__name__)

    if config_object is None:
        app.config.from_mapping(build_config())
    else:
        app.config.from_object(config_object)

    db.init_app(app)

    from .routes.main import main_bp

    app.register_blueprint(main_bp)

    return app
