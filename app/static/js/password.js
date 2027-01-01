(function () {
    "use strict";

    function setUpToggle(button) {
        var input = document.getElementById(button.dataset.passwordToggle);
        if (!input) {
            return;
        }

        var eyeOpen = button.querySelector(".password-eye-open");
        var eyeClosed = button.querySelector(".password-eye-closed");

        button.addEventListener("click", function () {
            var show = input.type === "password";
            input.type = show ? "text" : "password";
            button.setAttribute(
                "aria-label",
                show ? "Hide password" : "Show password"
            );
            button.setAttribute("aria-pressed", String(show));
            if (eyeOpen && eyeClosed) {
                eyeOpen.hidden = show;
                eyeClosed.hidden = !show;
            }
        });
    }

    document.querySelectorAll("[data-password-toggle]").forEach(setUpToggle);

    var passwordInput = document.getElementById("password");
    var confirmInput = document.getElementById("confirm_password");
    var rulesList = document.querySelector("[data-password-rules]");

    if (!passwordInput || !rulesList) {
        return;
    }

    var ruleElements = {};
    rulesList
        .querySelectorAll("[data-password-rule]")
        .forEach(function (element) {
            ruleElements[element.dataset.passwordRule] = element;
        });

    var checks = {
        length: function (value) {
            return value.length >= 8 && value.length <= 64;
        },
        uppercase: function (value) {
            return /[A-Z]/.test(value);
        },
        lowercase: function (value) {
            return /[a-z]/.test(value);
        },
        number: function (value) {
            return /[0-9]/.test(value);
        },
        special: function (value) {
            return /[!@#$%^&*_\-?]/.test(value);
        },
    };

    var mismatchMessage = document.querySelector(
        "[data-password-mismatch]"
    );

    function updateRuleState(element, passed) {
        element.classList.toggle("text-success", passed);
        element.classList.toggle("text-muted", !passed);
        element.dataset.passed = passed ? "true" : "false";

        var icon = element.querySelector("[data-password-rule-icon]");
        if (icon) {
            icon.textContent = passed ? "\u2713" : "\u25cb";
        }
    }

    function updateMismatch() {
        if (!confirmInput || !mismatchMessage) {
            return;
        }

        var hasValue = confirmInput.value.length > 0;
        var isMismatch =
            hasValue && confirmInput.value !== passwordInput.value;

        mismatchMessage.hidden = !isMismatch;
        mismatchMessage.textContent = isMismatch
            ? "Passwords must match."
            : "";
    }

    function updateRules() {
        var value = passwordInput.value;
        Object.keys(checks).forEach(function (ruleId) {
            if (ruleElements[ruleId]) {
                updateRuleState(ruleElements[ruleId], checks[ruleId](value));
            }
        });
        updateMismatch();
    }

    passwordInput.addEventListener("input", updateRules);
    if (confirmInput) {
        confirmInput.addEventListener("input", updateMismatch);
    }

    updateRules();
})();
