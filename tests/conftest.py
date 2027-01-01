import re

import pytest

from app import create_app
from app.extensions import db
from app.models import User

CSRF_PATTERN = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')
TEST_PASSWORD = "TestPass1!"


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


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def csrf_token():
    def _csrf_token(client, path):
        response = client.get(path)
        assert response.status_code == 200
        match = CSRF_PATTERN.search(response.get_data(as_text=True))
        assert match is not None, f"CSRF token not found on {path}"
        return match.group(1)

    return _csrf_token


@pytest.fixture
def post_form(csrf_token):
    def _post_form(client, path, data=None, token_path=None, csrf=True):
        payload = dict(data or {})
        if csrf:
            payload["csrf_token"] = csrf_token(
                client, token_path or path
            )
        return client.post(path, data=payload)

    return _post_form


@pytest.fixture
def user_factory(app):
    def _create_user(
        email="user@example.com",
        role="freelancer",
        password=TEST_PASSWORD,
        full_name="Test User",
    ):
        with app.app_context():
            user = User(full_name=full_name, email=email, role=role)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            return user.user_id

    return _create_user


@pytest.fixture
def login(client, csrf_token):
    def _login(email, password=TEST_PASSWORD):
        token = csrf_token(client, "/login")
        return client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": email,
                "password": password,
            },
        )

    return _login
