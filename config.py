import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

REQUIRED_SETTINGS = (
    "SECRET_KEY",
    "DB_USER",
    "DB_PASSWORD",
    "DB_NAME",
    "DB_HOST",
    "DB_PORT",
)


class SettingsError(RuntimeError):
    """Raised when required application settings are missing."""


def validate_settings(env):
    """Raise SettingsError if any required setting is missing or blank."""
    missing = [
        key for key in REQUIRED_SETTINGS if not str(env.get(key, "")).strip()
    ]
    if missing:
        raise SettingsError(
            "Missing required environment settings: " + ", ".join(missing)
        )
    return env


def build_database_uri(env):
    """Build the MySQL SQLAlchemy URI, URL-encoding the credentials."""
    validate_settings(env)
    user = quote_plus(env["DB_USER"])
    password = quote_plus(env["DB_PASSWORD"])
    host = env["DB_HOST"]
    port = env["DB_PORT"]
    name = env["DB_NAME"]
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


def build_config(env=None):
    """Load settings from the given mapping or from .env / environment."""
    if env is None:
        load_dotenv()
        env = os.environ
    validate_settings(env)
    return {
        "SECRET_KEY": env["SECRET_KEY"],
        "SQLALCHEMY_DATABASE_URI": build_database_uri(env),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
    }
