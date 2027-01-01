import pytest

from config import REQUIRED_SETTINGS, SettingsError, build_config, build_database_uri

VALID_ENV = {
    "SECRET_KEY": "test-secret",
    "DB_USER": "matcher",
    "DB_PASSWORD": "p@ss:word/1#",
    "DB_NAME": "freelance_matcher",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3306",
}


def test_missing_settings_are_reported():
    with pytest.raises(SettingsError) as exc_info:
        build_config(env={})

    message = str(exc_info.value)
    for key in REQUIRED_SETTINGS:
        assert key in message


def test_partial_settings_reports_only_missing_keys():
    env = {k: v for k, v in VALID_ENV.items() if k not in ("DB_PASSWORD", "DB_NAME")}
    with pytest.raises(SettingsError) as exc_info:
        build_config(env=env)

    message = str(exc_info.value)
    assert "DB_PASSWORD" in message
    assert "DB_NAME" in message
    assert "SECRET_KEY" not in message


def test_password_is_url_encoded_in_database_uri():
    uri = build_database_uri(VALID_ENV)
    assert uri.startswith("mysql+pymysql://matcher:p%40ss%3Aword%2F1%23@127.0.0.1:3306/freelance_matcher")
