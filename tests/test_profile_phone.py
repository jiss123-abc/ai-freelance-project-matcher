import re
from pathlib import Path

from sqlalchemy import select

from app.extensions import db
from app.models import ClientProfile, FreelancerProfile, Skill
from app.phone import (
    split_stored_phone,
    validate_and_format_phone,
)


def assert_selected_option(html, value):
    assert re.search(
        r'<option[^>]*selected[^>]*value="'
        + re.escape(value)
        + r'"|<option[^>]*value="'
        + re.escape(value)
        + r'"[^>]*selected',
        html,
    ), f"Option {value} was not selected"


def get_freelancer_profile(app, user_id):
    with app.app_context():
        return db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )


def get_client_profile(app, user_id):
    with app.app_context():
        return db.session.scalar(
            select(ClientProfile).where(
                ClientProfile.user_id == user_id
            )
        )


def test_phone_helpers_validate_and_split_safely():
    assert validate_and_format_phone("+91", "") == (None, "", None)
    assert validate_and_format_phone("+91", "9876543210") == (
        "+919876543210",
        "9876543210",
        None,
    )
    assert validate_and_format_phone("+91", "+91 98765 43210") == (
        "+919876543210",
        "9876543210",
        None,
    )
    assert validate_and_format_phone("+91", "919876543210") == (
        "+919876543210",
        "9876543210",
        None,
    )
    canonical, _national, error = validate_and_format_phone(
        "+91", "5876543210"
    )
    assert canonical is None
    assert "10 digits starting with 6, 7, 8 or 9" in error

    canonical, _national, error = validate_and_format_phone(
        "+91", "98765432101"
    )
    assert canonical is None
    assert "10 digits" in error

    canonical, _national, error = validate_and_format_phone(
        "+44", "123456"
    )
    assert canonical == "+44123456"
    assert error is None

    canonical, _national, error = validate_and_format_phone(
        "+44", "12345678901234"
    )
    assert canonical == "+4412345678901234"
    assert error is None

    for bad in ("12345", "123456789012345"):
        canonical, _national, error = validate_and_format_phone(
            "+44", bad
        )
        assert canonical is None
        assert "6 to 14 digits" in error

    canonical, _national, error = validate_and_format_phone(
        "+44", "12ab56"
    )
    assert canonical is None
    assert "digits only" in error

    canonical, _national, error = validate_and_format_phone(
        "+44", "+14155552671"
    )
    assert canonical is None
    assert "selected country code" in error

    assert split_stored_phone("+919876543210") == (
        "+91",
        "9876543210",
    )
    assert split_stored_phone("9876543210") == (
        "+91",
        "9876543210",
    )
    assert split_stored_phone("+91 98765-43210") == (
        "+91",
        "9876543210",
    )
    assert split_stored_phone("+14155552671") == (
        "+1",
        "4155552671",
    )
    assert split_stored_phone("555-0100") is None
    assert split_stored_phone("") is None


def test_profile_pages_show_india_selected_by_default_and_phone_script(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    html = client.get("/profile").get_data(as_text=True)
    assert 'name="phone_country"' in html
    assert_selected_option(html, "+91")
    assert 'name="phone"' in html
    assert 'type="tel"' in html
    assert "data-phone-field" in html
    assert "data-phone-country" in html
    assert "data-phone-number" in html
    assert 'id="phone-hint"' in html
    assert 'id="phone-error"' in html
    assert "js/phone.js" in html
    assert "data-confirm-modal" not in html


def test_company_profile_page_shows_india_selected_by_default(
    app, client, user_factory, login
):
    user_factory("client@example.com", role="client")
    login("client@example.com")
    html = client.get("/company").get_data(as_text=True)
    assert 'name="phone_country"' in html
    assert_selected_option(html, "+91")
    assert "data-phone-field" in html
    assert "js/phone.js" in html


def test_profile_save_redirects_home_and_shows_success(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    response = client.post(
        "/profile",
        data={
            "csrf_token": csrf_token(client, "/profile"),
            "phone_country": "+91",
            "phone": "9876543210",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert response.request.path == "/"
    html = response.get_data(as_text=True)
    assert re.search(
        r"alert-success[^>]*>\s*Profile saved", html
    )

    client.post(
        "/logout", data={"csrf_token": csrf_token(client, "/")}
    )
    user_factory("client@example.com", role="client")
    login("client@example.com")
    response = client.post(
        "/company",
        data={
            "csrf_token": csrf_token(client, "/company"),
            "company_name": "Acme Ltd",
            "phone_country": "+91",
            "phone": "9876543210",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert response.request.path == "/"
    assert re.search(
        r"alert-success[^>]*>\s*Profile saved",
        response.get_data(as_text=True),
    )


def test_freelancer_phone_server_validation(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")

    for invalid in ("5876543210", "987654321", "98765432101", "98ab43210"):
        response = client.post(
            "/profile",
            data={
                "csrf_token": token,
                "phone_country": "+91",
                "phone": invalid,
            },
        )
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert f'value="{invalid}"' in html
        assert (
            "Indian phone numbers must be 10 digits" in html
            or "Enter digits only" in html
        )
        assert get_freelancer_profile(app, user_id).phone is None

    for valid in (
        "6123456789",
        "7123456789",
        "8123456789",
        "9123456789",
        "+91 91234 56789",
    ):
        response = client.post(
            "/profile",
            data={
                "csrf_token": token,
                "phone_country": "+91",
                "phone": valid,
            },
        )
        assert response.status_code == 302
        assert response.headers["Location"] == "/"
        expected_digits = re.sub(r"\D", "", valid)[-10:]
        assert (
            get_freelancer_profile(app, user_id).phone
            == "+91" + expected_digits
        )


def test_other_country_and_company_phone_validation(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory("client@example.com", role="client")
    login("client@example.com")
    token = csrf_token(client, "/company")

    response = client.post(
        "/company",
        data={
            "csrf_token": token,
            "company_name": "Acme Ltd",
            "phone_country": "+1",
            "phone": "4155552671",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    profile = get_client_profile(app, user_id)
    assert profile.phone == "+14155552671"
    assert profile.company_name == "Acme Ltd"
    html = client.get("/company").get_data(as_text=True)
    assert_selected_option(html, "+1")
    assert 'value="4155552671"' in html

    for invalid in ("12345", "123456789012345"):
        response = client.post(
            "/company",
            data={
                "csrf_token": token,
                "company_name": "Acme Ltd",
                "phone_country": "+44",
                "phone": invalid,
            },
        )
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Enter 6 to 14 digits for the selected country code." in html
        assert f'value="{invalid}"' in html
        assert get_client_profile(app, user_id).phone == "+14155552671"

    response = client.post(
        "/company",
        data={
            "csrf_token": token,
            "company_name": "Acme Ltd",
            "phone_country": "+999",
            "phone": "123456",
        },
    )
    assert response.status_code == 200
    assert "Not a valid choice" in response.get_data(as_text=True)


def test_existing_phone_number_is_split_and_not_double_prefixed(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(
            user_id=user_id, phone="+919876543210"
        )
        db.session.add(profile)
        db.session.commit()

    login("freelancer@example.com")
    html = client.get("/profile").get_data(as_text=True)
    assert_selected_option(html, "+91")
    assert 'value="9876543210"' in html
    assert 'value="+919876543210"' not in html

    token = csrf_token(client, "/profile")
    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
        },
    )
    assert response.status_code == 302
    assert get_freelancer_profile(app, user_id).phone == "+919876543210"

    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "+919876543210",
        },
    )
    assert response.status_code == 302
    assert get_freelancer_profile(app, user_id).phone == "+919876543210"

    with app.app_context():
        stored = db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )
        stored.phone = "9876543210"
        db.session.commit()
    html = client.get("/profile").get_data(as_text=True)
    assert_selected_option(html, "+91")
    assert 'value="9876543210"' in html
    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "9876543210",
        },
    )
    assert response.status_code == 302
    assert get_freelancer_profile(app, user_id).phone == "+919876543210"


def test_legacy_phone_displays_safely_and_requires_fix_or_clear(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    with app.app_context():
        profile = FreelancerProfile(
            user_id=user_id, phone="555-0100"
        )
        db.session.add(profile)
        db.session.commit()

    login("freelancer@example.com")
    response = client.get("/profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'value="555-0100"' in html
    assert_selected_option(html, "+91")

    token = csrf_token(client, "/profile")
    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "555-0100",
            "location": "Kochi",
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Indian phone numbers must be 10 digits" in html
    assert 'value="555-0100"' in html
    assert 'value="Kochi"' in html
    assert get_freelancer_profile(app, user_id).phone == "555-0100"

    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "",
        },
    )
    assert response.status_code == 302
    assert get_freelancer_profile(app, user_id).phone is None


def test_profile_errors_stay_on_form_and_keep_typed_values(
    app, client, user_factory, login, csrf_token
):
    with app.app_context():
        skill = Skill(skill_name="Python", skill_type="technical")
        db.session.add(skill)
        db.session.commit()
        skill_id = skill.skill_id

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")
    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "phone_country": "+91",
            "phone": "5876543210",
            "location": "Remote",
            "bio": "Backend developer",
            "interests": "APIs and data",
            "preferred_work_areas": "Web applications",
            "skills": [str(skill_id)],
        },
    )
    assert response.status_code == 200
    assert response.request.path == "/profile"
    html = response.get_data(as_text=True)
    assert "Indian phone numbers must be 10 digits" in html
    assert 'value="5876543210"' in html
    assert 'value="Remote"' in html
    assert "Backend developer" in html
    assert "APIs and data" in html
    assert "Web applications" in html
    assert re.search(
        r'<input[^>]*name="skills"[^>]*value="'
        + str(skill_id)
        + r'"[^>]*checked|'
        r'<input[^>]*checked[^>]*name="skills"[^>]*value="'
        + str(skill_id)
        + r'"',
        html,
    )

    client.post(
        "/logout", data={"csrf_token": csrf_token(client, "/")}
    )
    user_factory("client@example.com", role="client")
    login("client@example.com")
    token = csrf_token(client, "/company")
    response = client.post(
        "/company",
        data={
            "csrf_token": token,
            "company_name": "Acme Ltd",
            "company_description": "We build things",
            "phone_country": "+44",
            "phone": "12345",
            "location": "London",
        },
    )
    assert response.status_code == 200
    assert response.request.path == "/company"
    html = response.get_data(as_text=True)
    assert "Enter 6 to 14 digits for the selected country code." in html
    assert 'value="Acme Ltd"' in html
    assert "We build things" in html
    assert 'value="12345"' in html
    assert 'value="London"' in html
    assert_selected_option(html, "+44")


def test_phone_script_contains_validation_rules():
    script = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "static"
        / "js"
        / "phone.js"
    ).read_text(encoding="utf-8")
    assert 'DEFAULT_COUNTRY = "+91"' in script
    assert "/^[6-9][0-9]{9}$/" in script
    assert "compact.length < 6 || compact.length > 14" in script
    assert "event.preventDefault()" in script
    assert "data-phone-field" in script
    assert "data-phone-country" in script
    assert "data-phone-number" in script
