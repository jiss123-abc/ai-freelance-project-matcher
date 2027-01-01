import re

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64
PASSWORD_SPECIAL_CHARS = "!@#$%^&*_-?"
PASSWORD_SPECIAL_PATTERN = re.compile(r"[!@#$%^&*_\-?]")
PASSWORD_UPPERCASE_PATTERN = re.compile(r"[A-Z]")
PASSWORD_LOWERCASE_PATTERN = re.compile(r"[a-z]")
PASSWORD_NUMBER_PATTERN = re.compile(r"[0-9]")

PASSWORD_RULES = (
    {
        "id": "length",
        "label": "8 to 64 characters",
        "error": "Password must be 8 to 64 characters long.",
        "check": lambda value: (
            PASSWORD_MIN_LENGTH <= len(value) <= PASSWORD_MAX_LENGTH
        ),
    },
    {
        "id": "uppercase",
        "label": "At least one uppercase letter (A-Z)",
        "error": "Password must contain at least one uppercase letter (A-Z).",
        "check": lambda value: bool(PASSWORD_UPPERCASE_PATTERN.search(value)),
    },
    {
        "id": "lowercase",
        "label": "At least one lowercase letter (a-z)",
        "error": "Password must contain at least one lowercase letter (a-z).",
        "check": lambda value: bool(PASSWORD_LOWERCASE_PATTERN.search(value)),
    },
    {
        "id": "number",
        "label": "At least one number (0-9)",
        "error": "Password must contain at least one number (0-9).",
        "check": lambda value: bool(PASSWORD_NUMBER_PATTERN.search(value)),
    },
    {
        "id": "special",
        "label": (
            "At least one special character from: ! @ # $ % ^ & * _ - ?"
        ),
        "error": (
            "Password must contain at least one special character from: "
            "! @ # $ % ^ & * _ - ?"
        ),
        "check": lambda value: bool(PASSWORD_SPECIAL_PATTERN.search(value)),
    },
)


def password_rule_checks(password):
    value = password or ""
    return {
        rule["id"]: bool(rule["check"](value)) for rule in PASSWORD_RULES
    }


def password_policy_errors(password):
    value = password or ""
    return [
        rule["error"]
        for rule in PASSWORD_RULES
        if not rule["check"](value)
    ]
