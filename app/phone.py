import re

DEFAULT_PHONE_COUNTRY = "+91"

PHONE_COUNTRY_CHOICES = (
    ("+91", "India (+91)"),
    ("+1", "United States / Canada (+1)"),
    ("+44", "United Kingdom (+44)"),
    ("+61", "Australia (+61)"),
    ("+64", "New Zealand (+64)"),
    ("+971", "United Arab Emirates (+971)"),
    ("+966", "Saudi Arabia (+966)"),
    ("+974", "Qatar (+974)"),
    ("+965", "Kuwait (+965)"),
    ("+968", "Oman (+968)"),
    ("+973", "Bahrain (+973)"),
    ("+60", "Malaysia (+60)"),
    ("+65", "Singapore (+65)"),
    ("+81", "Japan (+81)"),
    ("+86", "China (+86)"),
    ("+82", "South Korea (+82)"),
    ("+63", "Philippines (+63)"),
    ("+62", "Indonesia (+62)"),
    ("+66", "Thailand (+66)"),
    ("+880", "Bangladesh (+880)"),
    ("+94", "Sri Lanka (+94)"),
    ("+977", "Nepal (+977)"),
    ("+92", "Pakistan (+92)"),
    ("+49", "Germany (+49)"),
    ("+33", "France (+33)"),
    ("+39", "Italy (+39)"),
    ("+34", "Spain (+34)"),
    ("+31", "Netherlands (+31)"),
    ("+41", "Switzerland (+41)"),
    ("+46", "Sweden (+46)"),
    ("+47", "Norway (+47)"),
    ("+45", "Denmark (+45)"),
    ("+353", "Ireland (+353)"),
    ("+7", "Russia / Kazakhstan (+7)"),
    ("+90", "Turkey (+90)"),
    ("+27", "South Africa (+27)"),
    ("+20", "Egypt (+20)"),
    ("+234", "Nigeria (+234)"),
    ("+254", "Kenya (+254)"),
    ("+55", "Brazil (+55)"),
    ("+52", "Mexico (+52)"),
    ("+54", "Argentina (+54)"),
)

SUPPORTED_COUNTRY_CODES = tuple(
    code for code, _label in PHONE_COUNTRY_CHOICES
)
_CODES_BY_LENGTH = sorted(
    SUPPORTED_COUNTRY_CODES, key=len, reverse=True
)
_PHONE_SEPARATORS = re.compile(r"[\s\-().]")
_INDIAN_NUMBER = re.compile(r"^[6-9][0-9]{9}$")


def is_valid_indian_number(digits):
    return bool(_INDIAN_NUMBER.match(digits))


def is_valid_national_number(country_code, digits):
    if not digits.isdigit():
        return False
    if country_code == DEFAULT_PHONE_COUNTRY:
        return is_valid_indian_number(digits)
    return 6 <= len(digits) <= 14


def _compact_phone(value):
    return _PHONE_SEPARATORS.sub("", str(value).strip())


def split_stored_phone(value):
    """Split a stored phone value into (country_code, national_digits).

    Returns None when the stored value cannot be safely interpreted.
    """
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None

    compact = _compact_phone(raw)
    if compact.startswith("+"):
        rest = compact[1:]
        for code in _CODES_BY_LENGTH:
            code_digits = code[1:]
            if rest.startswith(code_digits):
                national = rest[len(code_digits):]
                if is_valid_national_number(code, national):
                    return code, national
        return None

    if not compact.isdigit():
        return None

    # Existing bare Indian numbers are treated as +91 numbers.
    if is_valid_indian_number(compact):
        return DEFAULT_PHONE_COUNTRY, compact
    if (
        len(compact) == 12
        and compact.startswith("91")
        and is_valid_indian_number(compact[2:])
    ):
        return DEFAULT_PHONE_COUNTRY, compact[2:]

    # Bare numbers that include a recognised country code.
    for code in _CODES_BY_LENGTH:
        code_digits = code[1:]
        if compact.startswith(code_digits):
            national = compact[len(code_digits):]
            if is_valid_national_number(code, national):
                return code, national
    return None


def validate_and_format_phone(country_code, raw):
    """Return (canonical_value, local_digits, error_message)."""
    if country_code not in SUPPORTED_COUNTRY_CODES:
        return None, None, "Select a valid country code."

    text = "" if raw is None else str(raw).strip()
    if not text:
        return None, "", None

    compact = _compact_phone(text)
    if compact.startswith("+"):
        if not compact.startswith(country_code):
            return (
                None,
                None,
                "Use the selected country code or enter only the local number.",
            )
        compact = compact[len(country_code):]

    if not compact.isdigit():
        return (
            None,
            None,
            "Enter digits only (spaces and hyphens are allowed).",
        )

    if country_code == DEFAULT_PHONE_COUNTRY:
        if (
            len(compact) == 12
            and compact.startswith("91")
            and is_valid_indian_number(compact[2:])
        ):
            compact = compact[2:]
        if not is_valid_indian_number(compact):
            return (
                None,
                None,
                "Indian phone numbers must be 10 digits starting with "
                "6, 7, 8 or 9.",
            )
    elif not 6 <= len(compact) <= 14:
        return (
            None,
            None,
            "Enter 6 to 14 digits for the selected country code.",
        )

    return country_code + compact, compact, None


def populate_form_phone_from_stored(form, stored_phone):
    """Populate phone fields from a stored value on GET requests."""
    parsed = split_stored_phone(stored_phone)
    if parsed is None:
        form.phone_country.data = DEFAULT_PHONE_COUNTRY
        form.phone.data = "" if stored_phone is None else str(stored_phone)
        return
    country_code, national = parsed
    form.phone_country.data = country_code
    form.phone.data = national
