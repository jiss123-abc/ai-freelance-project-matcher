(function () {
    "use strict";

    var form = document.querySelector("[data-experience-form]");
    if (!form) {
        return;
    }

    var startInput = document.getElementById("start_date");
    var endInput = document.getElementById("end_date");
    var workingInput = document.getElementById("currently_working");
    var today = (form.dataset.today || "").trim();

    if (!today) {
        var now = new Date();
        var month = String(now.getMonth() + 1);
        var day = String(now.getDate());
        if (month.length < 2) {
            month = "0" + month;
        }
        if (day.length < 2) {
            day = "0" + day;
        }
        today = now.getFullYear() + "-" + month + "-" + day;
    }

    function setError(name, message) {
        var element = form.querySelector(
            '[data-date-error="' + name + '"]'
        );
        if (!element) {
            return;
        }
        element.textContent = message || "";
        element.hidden = !message;
    }

    function clearError(name) {
        setError(name, "");
    }

    function syncLimits() {
        if (startInput) {
            startInput.max = today;
        }
        if (endInput) {
            endInput.max = today;
            if (startInput && startInput.value) {
                endInput.min = startInput.value;
            } else {
                endInput.removeAttribute("min");
            }
        }
    }

    function syncWorkingState() {
        if (!workingInput || !endInput) {
            return;
        }
        if (workingInput.checked) {
            endInput.value = "";
            endInput.disabled = true;
            endInput.required = false;
            clearError("end_date");
        } else {
            endInput.disabled = false;
            endInput.required = true;
            syncLimits();
        }
    }

    function validateDates() {
        var valid = true;
        clearError("start_date");
        clearError("end_date");

        var startValue = startInput ? startInput.value.trim() : "";
        if (!startValue) {
            setError("start_date", "Start date is required.");
            valid = false;
        } else if (startValue > today) {
            setError(
                "start_date",
                "Start date cannot be later than today."
            );
            valid = false;
        }

        if (workingInput && workingInput.checked) {
            if (endInput) {
                endInput.value = "";
                endInput.disabled = true;
                endInput.required = false;
            }
            clearError("end_date");
            return valid;
        }

        if (endInput) {
            endInput.disabled = false;
            endInput.required = true;
        }
        var endValue = endInput ? endInput.value.trim() : "";
        if (!endValue) {
            setError(
                "end_date",
                "End date is required unless " +
                    "'I currently work here' is checked."
            );
            valid = false;
        } else if (endValue > today) {
            setError(
                "end_date",
                "End date cannot be later than today."
            );
            valid = false;
        } else if (startValue && endValue < startValue) {
            setError(
                "end_date",
                "End date cannot be before start date."
            );
            valid = false;
        }

        return valid;
    }

    syncLimits();
    syncWorkingState();

    if (workingInput) {
        workingInput.addEventListener("change", function () {
            syncWorkingState();
            if (!workingInput.checked) {
                clearError("end_date");
            }
        });
    }

    if (startInput) {
        startInput.addEventListener("input", function () {
            syncLimits();
            clearError("start_date");
        });
        startInput.addEventListener("change", function () {
            syncLimits();
            clearError("start_date");
        });
    }

    if (endInput) {
        endInput.addEventListener("input", function () {
            clearError("end_date");
        });
        endInput.addEventListener("change", function () {
            clearError("end_date");
        });
    }

    form.addEventListener("submit", function (event) {
        syncLimits();
        if (!validateDates()) {
            event.preventDefault();
        }
    });
})();
