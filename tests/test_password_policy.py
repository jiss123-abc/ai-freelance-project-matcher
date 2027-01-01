import pytest

from app.password_policy import password_policy_errors, password_rule_checks

VALID_PASSWORD = "TestPass1!"


def test_valid_password_passes_all_rules():
    assert password_policy_errors(VALID_PASSWORD) == []
    assert all(password_rule_checks(VALID_PASSWORD).values())


@pytest.mark.parametrize(
    "password,failed_rule",
    [
        ("Ab1!abc", "length"),
        ("A" * 62 + "b1!", "length"),
        ("abcdefg1!", "uppercase"),
        ("ABCDEFG1!", "lowercase"),
        ("Abcdefgh!", "number"),
        ("Abcdefg1", "special"),
        ("Abcdefg1(", "special"),
    ],
)
def test_invalid_password_reports_failed_rule(password, failed_rule):
    checks = password_rule_checks(password)
    assert checks[failed_rule] is False
    assert password_policy_errors(password) != []


def test_allowed_special_characters():
    for special in "!@#$%^&*_-?":
        password = f"Abcdefg1{special}"
        assert password_policy_errors(password) == []
