import re

import pytest

from app.decorators import role_required
from app.extensions import db
from app.models import User

CSRF_PATTERN = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')


def get_csrf_token(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = CSRF_PATTERN.search(response.get_data(as_text=True))
    assert match is not None, f"CSRF token not found on {path}"
    return match.group(1)


def create_user(
    app,
    email,
    role="freelancer",
    password="password123",
    full_name="Test User",
):
    with app.app_context():
        user = User(full_name=full_name, email=email, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user.user_id


def find_user(app, email):
    with app.app_context():
        return db.session.scalar(db.select(User).where(User.email == email))


def post_register(
    client,
    email="new@example.com",
    role="freelancer",
    password="password123",
    confirm_password=None,
    include_csrf=True,
):
    data = {
        "full_name": "New User",
        "email": email,
        "role": role,
        "password": password,
        "confirm_password": (
            password if confirm_password is None else confirm_password
        ),
        "submit": "Register",
    }
    if include_csrf:
        data["csrf_token"] = get_csrf_token(client, "/register")
    return client.post("/register", data=data)


def post_login(client, email, password):
    token = get_csrf_token(client, "/login")
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": password,
            "submit": "Log in",
        },
    )


@pytest.mark.parametrize("role", ["freelancer", "client"])
def test_register_allowed_roles(app, role):
    client = app.test_client()
    email = f"{role}@example.com"

    response = post_register(client, email=email, role=role)

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]

    user = find_user(app, email)
    assert user is not None
    assert user.role == role
    assert user.password_hash != "password123"
    assert user.check_password("password123")
    assert not user.check_password("wrong-password")


def test_register_rejects_admin_role_even_if_request_tampered(app):
    client = app.test_client()

    response = post_register(client, email="admin@example.com", role="admin")

    assert response.status_code in (200, 400)
    assert find_user(app, "admin@example.com") is None
    with app.app_context():
        assert (
            db.session.scalar(db.select(User).where(User.role == "admin"))
            is None
        )


def test_register_rejects_duplicate_email(app):
    create_user(app, "taken@example.com")
    client = app.test_client()

    response = post_register(client, email="TAKEN@example.com")

    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)
    with app.app_context():
        count = db.session.scalar(
            db.select(db.func.count()).select_from(User).where(
                User.email == "taken@example.com"
            )
        )
    assert count == 1


def test_register_rejects_password_mismatch(app):
    client = app.test_client()

    response = post_register(
        client,
        email="mismatch@example.com",
        password="password123",
        confirm_password="different123",
    )

    assert response.status_code == 200
    assert find_user(app, "mismatch@example.com") is None


def test_login_success_and_logout(app):
    user_id = create_user(app, "login@example.com")
    client = app.test_client()

    response = post_login(client, "LOGIN@example.com", "password123")

    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session.get("_user_id") == str(user_id)

    response = client.post(
        "/logout",
        data={"csrf_token": get_csrf_token(client, "/")},
    )
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session.get("_user_id") is None


def test_login_rejects_invalid_credentials(app):
    create_user(app, "login@example.com")
    client = app.test_client()

    response = post_login(client, "login@example.com", "wrong-password")

    assert response.status_code == 200
    assert "Invalid email or password." in response.get_data(as_text=True)
    with client.session_transaction() as session:
        assert session.get("_user_id") is None


def test_register_and_login_require_csrf_token(app):
    client = app.test_client()

    register_response = post_register(
        client, email="nocsrf@example.com", include_csrf=False
    )
    assert register_response.status_code == 400
    assert find_user(app, "nocsrf@example.com") is None

    login_response = client.post(
        "/login",
        data={"email": "nocsrf@example.com", "password": "password123"},
    )
    assert login_response.status_code == 400


def test_logout_requires_post_and_csrf(app):
    create_user(app, "logout@example.com")
    client = app.test_client()
    post_login(client, "logout@example.com", "password123")

    response = client.get("/logout")
    assert response.status_code == 405

    response = client.post("/logout")
    assert response.status_code == 400


def test_role_required_blocks_anonymous_wrong_role_and_allows_role(app):
    def admin_view():
        return "admin area"

    app.add_url_rule(
        "/test/admin",
        "test_admin",
        role_required("admin")(admin_view),
    )

    anonymous_client = app.test_client()
    response = anonymous_client.get("/test/admin")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]

    create_user(app, "freelancer@example.com", role="freelancer")
    freelancer_client = app.test_client()
    post_login(freelancer_client, "freelancer@example.com", "password123")
    response = freelancer_client.get("/test/admin")
    assert response.status_code == 403

    create_user(app, "admin@example.com", role="admin")
    admin_client = app.test_client()
    post_login(admin_client, "admin@example.com", "password123")
    response = admin_client.get("/test/admin")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "admin area"


def test_create_admin_command_hashes_password_and_hides_it(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["create-admin"],
        input="Admin User\nadmin@example.com\nsecret123\nsecret123\n",
    )

    assert result.exit_code == 0, result.output
    assert "secret123" not in result.output

    admin = find_user(app, "admin@example.com")
    assert admin is not None
    assert admin.role == "admin"
    assert admin.password_hash != "secret123"
    assert admin.check_password("secret123")

    duplicate = runner.invoke(
        args=["create-admin"],
        input="Another Admin\nadmin@example.com\nsecret123\nsecret123\n",
    )
    assert duplicate.exit_code != 0
    assert "already exists" in duplicate.output
