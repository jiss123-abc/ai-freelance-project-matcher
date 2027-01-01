import pytest

from app import create_app
from app.extensions import db


def make_test_app(db_path):
    config = type(
        "TestConfig",
        (),
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        },
    )
    return create_app(config)


@pytest.fixture
def app_factory(tmp_path):
    def _make_app(filename="test.sqlite3"):
        return make_test_app((tmp_path / filename).as_posix())

    return _make_app


@pytest.fixture
def app(app_factory):
    application = app_factory()
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()
