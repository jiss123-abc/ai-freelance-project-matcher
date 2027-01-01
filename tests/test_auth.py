import re

import pytest

from app.decorators import role_required
from app.extensions import db
from app.models import User

CSRF_PATTERN = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')
VALID_PASSWORD = "TestPass1!"
ADMIN_PASSWORD = "AdminPass1!"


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
    password=VALID_PASSWORD,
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
    password=VALID_PASSWORD,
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
    assert user.password_hash != VALID_PASSWORD
    assert user.check_password(VALID_PASSWORD)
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
        password=VALID_PASSWORD,
        confirm_password="DifferentPass1!",
    )

    assert response.status_code == 200
    assert "Passwords must match." in response.get_data(as_text=True)
    assert find_user(app, "mismatch@example.com") is None


@pytest.mark.parametrize(
    "weak_password,expected_error",
    [
        ("Ab1!abc", "8 to 64 characters"),
        ("A" * 62 + "b1!", "8 to 64 characters"),
        ("abcdefg1!", "uppercase letter"),
        ("ABCDEFG1!", "lowercase letter"),
        ("Abcdefgh!", "number (0-9)"),
        ("Abcdefg1", "special character"),
        ("Abcdefg1(", "special character"),
    ],
)
def test_register_rejects_weak_passwords(app, weak_password, expected_error):
    client = app.test_client()
    email = "weak@example.com"

    response = post_register(
        client,
        email=email,
        password=weak_password,
        confirm_password=weak_password,
    )

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Password must" in html
    assert expected_error in html
    assert find_user(app, email) is None


def test_register_accepts_password_policy_boundaries(app):
    client = app.test_client()
    min_length_password = "Abcdef1!"
    max_length_password = "A" + "b" * 61 + "1!"
    assert len(min_length_password) == 8
    assert len(max_length_password) == 64

    for email, password in (
        ("min@example.com", min_length_password),
        ("max@example.com", max_length_password),
    ):
        response = post_register(client, email=email, password=password)
        assert response.status_code == 302
        user = find_user(app, email)
        assert user is not None
        assert user.password_hash != password
        assert user.check_password(password)


def test_login_success_and_logout(app):
    user_id = create_user(app, "login@example.com")
    client = app.test_client()

    response = post_login(client, "LOGIN@example.com", VALID_PASSWORD)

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


def test_login_still_allows_legacy_weak_password(app):
    user_id = create_user(app, "legacy@example.com", password="oldpass")
    client = app.test_client()

    response = post_login(client, "legacy@example.com", "oldpass")

    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session.get("_user_id") == str(user_id)


def test_register_and_login_require_csrf_token(app):
    client = app.test_client()

    register_response = post_register(
        client, email="nocsrf@example.com", include_csrf=False
    )
    assert register_response.status_code == 400
    assert find_user(app, "nocsrf@example.com") is None

    login_response = client.post(
        "/login",
        data={"email": "nocsrf@example.com", "password": VALID_PASSWORD},
    )
    assert login_response.status_code == 400


def test_logout_requires_post_and_csrf(app):
    create_user(app, "logout@example.com")
    client = app.test_client()
    post_login(client, "logout@example.com", VALID_PASSWORD)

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
    post_login(freelancer_client, "freelancer@example.com", VALID_PASSWORD)
    response = freelancer_client.get("/test/admin")
    assert response.status_code == 403

    create_user(app, "admin@example.com", role="admin")
    admin_client = app.test_client()
    post_login(admin_client, "admin@example.com", VALID_PASSWORD)
    response = admin_client.get("/test/admin")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "admin area"


def test_register_and_login_render_password_controls(app):
    client = app.test_client()

    register_html = client.get("/register").get_data(as_text=True)
    assert 'data-password-toggle="password"' in register_html
    assert 'data-password-toggle="confirm_password"' in register_html
    assert "data-password-rules" in register_html
    assert "8 to 64 characters" in register_html
    assert "uppercase letter (A-Z)" in register_html
    assert "lowercase letter (a-z)" in register_html
    assert "number (0-9)" in register_html
    assert "special character from: ! @ # $ % ^ &amp; * _ - ?" in register_html
    assert "js/password.js" in register_html

    login_html = client.get("/login").get_data(as_text=True)
    assert 'data-password-toggle="password"' in login_html
    assert "js/password.js" in login_html
    assert "data-password-rules" not in login_html

    script = client.get("/static/js/password.js")
    assert script.status_code == 200
    assert b"data-password-toggle" in script.data
    assert b"Passwords must match." in script.data


def test_create_admin_command_hashes_password_and_hides_it(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["create-admin"],
        input=f"Admin User\nadmin@example.com\n{ADMIN_PASSWORD}\n{ADMIN_PASSWORD}\n",
    )

    assert result.exit_code == 0, result.output
    assert ADMIN_PASSWORD not in result.output

    admin = find_user(app, "admin@example.com")
    assert admin is not None
    assert admin.role == "admin"
    assert admin.password_hash != ADMIN_PASSWORD
    assert admin.check_password(ADMIN_PASSWORD)

    duplicate = runner.invoke(
        args=["create-admin"],
        input=(
            f"Another Admin\nadmin@example.com\n"
            f"{ADMIN_PASSWORD}\n{ADMIN_PASSWORD}\n"
        ),
    )
    assert duplicate.exit_code != 0
    assert "already exists" in duplicate.output


def test_create_admin_command_rejects_weak_password(app):
    runner = app.test_cli_runner()

    result = runner.invoke(
        args=["create-admin"],
        input="Weak Admin\nweakadmin@example.com\nweakpass\nweakpass\n",
    )

    assert result.exit_code != 0
    assert "Password must" in result.output
    assert "uppercase letter" in result.output
    assert find_user(app, "weakadmin@example.com") is None
