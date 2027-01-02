(function () {
    "use strict";

    var DEFAULT_COUNTRY = "+91";
    var FIELDS = document.querySelectorAll("[data-phone-field]");

    function compactNumber(value) {
        return String(value || "")
            .trim()
            .replace(/[\s\-().]/g, "");
    }

    function isValidIndian(digits) {
        return /^[6-9][0-9]{9}$/.test(digits);
    }

    function validatePhone(country, raw) {
        var text = String(raw || "").trim();
        if (!text) {
            return "";
        }

        var compact = compactNumber(text);
        if (compact.charAt(0) === "+") {
            if (compact.indexOf(country) !== 0) {
                return (
                    "Use the selected country code or enter only the " +
                    "local number."
                );
            }
            compact = compact.slice(country.length);
        }

        if (!/^[0-9]+$/.test(compact)) {
            return "Enter digits only (spaces and hyphens are allowed).";
        }

        if (country === DEFAULT_COUNTRY) {
            if (
                compact.length === 12 &&
                compact.indexOf("91") === 0 &&
                isValidIndian(compact.slice(2))
            ) {
                compact = compact.slice(2);
            }
            if (!isValidIndian(compact)) {
                return (
                    "Indian phone numbers must be 10 digits starting " +
                    "with 6, 7, 8 or 9."
                );
            }
            return "";
        }

        if (compact.length < 6 || compact.length > 14) {
            return "Enter 6 to 14 digits for the selected country code.";
        }
        return "";
    }

    function hintText(country) {
        if (country === DEFAULT_COUNTRY) {
            return (
                "For +91, enter 10 digits starting with 6, 7, 8 or 9. " +
                "Spaces and hyphens are allowed."
            );
        }
        return (
            "For " +
            country +
            ", enter 6 to 14 digits. Spaces and hyphens are allowed."
        );
    }

    Array.prototype.forEach.call(FIELDS, function (field) {
        var countrySelect = field.querySelector("[data-phone-country]");
        var numberInput = field.querySelector("[data-phone-number]");
        var errorBox = field.querySelector("[data-phone-error]");
        var hintBox = field.querySelector("[data-phone-hint]");
        var form = field.closest("form");

        if (!countrySelect || !numberInput) {
            return;
        }

        function showError(message) {
            if (!errorBox) {
                return;
            }
            errorBox.textContent = message;
            errorBox.hidden = !message;
            if (message) {
                numberInput.setAttribute("aria-invalid", "true");
            } else {
                numberInput.removeAttribute("aria-invalid");
            }
        }

        function updateHint() {
            if (hintBox) {
                hintBox.textContent = hintText(countrySelect.value);
            }
        }

        countrySelect.addEventListener("change", function () {
            updateHint();
            showError("");
        });

        numberInput.addEventListener("input", function () {
            showError("");
        });

        if (form) {
            form.addEventListener("submit", function (event) {
                var message = validatePhone(
                    countrySelect.value,
                    numberInput.value
                );
                if (message) {
                    showError(message);
                    numberInput.focus();
                    event.preventDefault();
                    return;
                }
                showError("");
            });
        }

        updateHint();
    });
})();
