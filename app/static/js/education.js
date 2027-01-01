(function () {
    "use strict";

    var form = document.querySelector("[data-education-form]");
    if (!form) {
        return;
    }

    var degreeInput = document.getElementById("degree");
    var fieldInput = document.getElementById("field_of_study");
    var fieldOtherInput = document.getElementById("field_is_other");
    var fieldWasAutoFilled = false;
    var FIRST_EDUCATION_YEAR = 1960;
    var degreeFieldMap = {};
    var lastDegreeValue = degreeInput
        ? degreeInput.value.trim()
        : "";

    function normalizeLookup(value) {
        var text = (value || "").toString();
        if (text.normalize) {
            text = text
                .normalize("NFKD")
                .replace(/[\u0300-\u036f]/g, "");
        }
        return text.toLowerCase();
    }

    function loadDegreeFieldMap() {
        var element = document.getElementById("degree-field-data");
        if (!element) {
            return;
        }
        try {
            var parsed = JSON.parse(element.textContent || "{}");
            if (!parsed || typeof parsed !== "object") {
                return;
            }
            Object.keys(parsed).forEach(function (key) {
                if (Array.isArray(parsed[key])) {
                    degreeFieldMap[normalizeLookup(key)] = parsed[key];
                }
            });
        } catch (error) {
            degreeFieldMap = {};
        }
    }

    function getDegreeFields(degree) {
        var key = normalizeLookup((degree || "").trim());
        if (!key) {
            return null;
        }
        if (
            Object.prototype.hasOwnProperty.call(degreeFieldMap, key)
        ) {
            return degreeFieldMap[key];
        }
        return null;
    }

    function fieldFitsDegree(field, fields) {
        var fieldKey = normalizeLookup((field || "").trim());
        return (fields || []).some(function (value) {
            return normalizeLookup(value) === fieldKey;
        });
    }

    function fieldIsOther() {
        if (!fieldOtherInput) {
            return false;
        }
        var value = (fieldOtherInput.value || "")
            .trim()
            .toLowerCase();
        return (
            value === "1" ||
            value === "true" ||
            value === "on" ||
            value === "yes"
        );
    }

    function setFieldOther(value) {
        if (!fieldOtherInput) {
            return;
        }
        fieldOtherInput.value = value ? "1" : "0";
    }

    function refreshFieldForDegree(degreeChanged) {
        if (!fieldInput) {
            return;
        }
        var degree = degreeInput
            ? degreeInput.value.trim()
            : "";
        if (!degree) {
            fieldInput.disabled = true;
            if (degreeChanged) {
                fieldInput.value = "";
                fieldWasAutoFilled = false;
                setFieldOther(false);
            }
            return;
        }
        fieldInput.disabled = false;
        if (!degreeChanged) {
            return;
        }
        setFieldOther(false);
        var fields = getDegreeFields(degree);
        var current = fieldInput.value.trim();
        if (
            fields !== null &&
            current &&
            !fieldFitsDegree(current, fields)
        ) {
            fieldInput.value = "";
            fieldWasAutoFilled = false;
        }
    }

    loadDegreeFieldMap();

    if (fieldInput) {
        function markFieldAsManual() {
            fieldWasAutoFilled = false;
        }
        fieldInput.addEventListener("input", markFieldAsManual);
        fieldInput.addEventListener("change", markFieldAsManual);
        fieldInput.addEventListener(
            "typeahead:select",
            function (event) {
                markFieldAsManual();
                if (event.detail && event.detail.other) {
                    fieldInput.value = "";
                    setFieldOther(true);
                } else {
                    setFieldOther(false);
                }
            }
        );
    }

    function fetchSuggestedField(degree) {
        if (!degreeInput || !fieldInput || !degree) {
            return;
        }
        var url =
            (fieldInput.dataset.suggestionsUrl || "/api/suggestions") +
            "?category=field_of_study&show_all=1&q=&degree=" +
            encodeURIComponent(degree);
        fetch(url, {
            method: "GET",
            headers: { Accept: "application/json" },
            credentials: "same-origin",
        })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("Field suggestion request failed");
                }
                return response.json();
            })
            .then(function (data) {
                if (degreeInput.value.trim() !== degree) {
                    return;
                }
                var fields = Array.isArray(data.results)
                    ? data.results
                    : [];
                if (fields.length === 1 && !fieldInput.value.trim()) {
                    fieldInput.value = fields[0];
                    fieldWasAutoFilled = true;
                    setFieldOther(false);
                } else if (
                    fieldWasAutoFilled &&
                    fieldInput.value.trim() &&
                    fields.length > 0 &&
                    !fieldFitsDegree(
                        fieldInput.value.trim(),
                        fields
                    )
                ) {
                    fieldInput.value = "";
                    fieldWasAutoFilled = false;
                }
            })
            .catch(function () {
                return;
            });
    }

    var startYear = document.getElementById("start_year");
    var endYear = document.getElementById("end_year");
    var yearHint = document.querySelector("[data-education-year-hint]");
    var yearError = document.querySelector(
        "[data-education-year-error]"
    );
    var currentYear = parseInt(form.dataset.currentYear || "", 10);
    if (isNaN(currentYear)) {
        currentYear = new Date().getFullYear();
    }

    var durationData = {
        default: { min_years: 0, max_years: 10 },
        rules: [],
    };
    var durationElement = document.getElementById(
        "degree-duration-data"
    );
    if (durationElement) {
        try {
            var parsed = JSON.parse(durationElement.textContent || "{}");
            if (parsed && typeof parsed === "object") {
                if (
                    parsed.default &&
                    typeof parsed.default === "object"
                ) {
                    durationData.default = parsed.default;
                }
                if (Array.isArray(parsed.rules)) {
                    durationData.rules = parsed.rules;
                }
            }
        } catch (error) {
            durationData = {
                default: { min_years: 0, max_years: 10 },
                rules: [],
            };
        }
    }

    function normalizeDegreeTokens(value) {
        var text = (value || "").toString();
        if (text.normalize) {
            text = text
                .normalize("NFKD")
                .replace(/[\u0300-\u036f]/g, "");
        }
        var matches = text.toLowerCase().match(/[a-z0-9]+/g);
        return matches || [];
    }

    function startsWithTokens(tokens, prefix) {
        if (!prefix.length || tokens.length < prefix.length) {
            return false;
        }
        for (var index = 0; index < prefix.length; index += 1) {
            if (tokens[index] !== prefix[index]) {
                return false;
            }
        }
        return true;
    }

    function getDegreeRule(degree) {
        var tokens = normalizeDegreeTokens(degree);
        var best = null;
        durationData.rules.forEach(function (rule) {
            var prefix = Array.isArray(rule.tokens) ? rule.tokens : [];
            if (
                startsWithTokens(tokens, prefix) &&
                (!best || prefix.length > best.tokens.length)
            ) {
                best = rule;
            }
        });
        if (best) {
            return {
                known: true,
                label: best.label || "",
                typical_years: Number(best.typical_years),
                min_years: Number(best.min_years),
                max_years: Number(best.max_years),
            };
        }
        return {
            known: false,
            label: "",
            typical_years: null,
            min_years: Number(durationData.default.min_years),
            max_years: Number(durationData.default.max_years),
        };
    }

    function setYearError(message) {
        if (!yearError) {
            return;
        }
        yearError.textContent = message || "";
        yearError.hidden = !message;
    }

    function updateYearHint(rule) {
        if (!yearHint) {
            return;
        }
        if (!degreeInput || !degreeInput.value.trim()) {
            yearHint.textContent =
                "Choose a degree to see its typical duration and " +
                "allowed year range.";
            return;
        }
        if (rule.known) {
            yearHint.textContent =
                rule.label +
                ": typical " +
                rule.typical_years +
                " years (allowed " +
                rule.min_years +
                "-" +
                rule.max_years +
                " years).";
        } else {
            yearHint.textContent =
                "Unknown degree: allowed duration " +
                rule.min_years +
                "-" +
                rule.max_years +
                " years.";
        }
    }

    function disableFutureStartOptions() {
        if (!startYear) {
            return;
        }
        Array.prototype.forEach.call(
            startYear.options,
            function (option) {
                if (!option.value) {
                    return;
                }
                var year = parseInt(option.value, 10);
                if (!isNaN(year) && year > currentYear) {
                    option.disabled = true;
                }
            }
        );
    }

    function updateYearState(options) {
        options = options || {};
        if (!startYear || !endYear) {
            return;
        }
        var start = parseInt(startYear.value, 10);
        var hasStart = !isNaN(start);
        var rule = getDegreeRule(
            degreeInput ? degreeInput.value : ""
        );
        var minEnd = hasStart ? start + rule.min_years : null;
        var maxEnd = hasStart
            ? Math.min(start + rule.max_years, currentYear)
            : null;

        Array.prototype.forEach.call(
            endYear.options,
            function (option) {
                if (!option.value) {
                    option.disabled = false;
                    return;
                }
                var year = parseInt(option.value, 10);
                option.disabled =
                    !hasStart ||
                    isNaN(year) ||
                    year < minEnd ||
                    year > maxEnd;
            }
        );

        if (options.clearInvalid !== false && endYear.value) {
            var selected = parseInt(endYear.value, 10);
            if (
                isNaN(selected) ||
                !hasStart ||
                selected < minEnd ||
                selected > maxEnd
            ) {
                endYear.value = "";
            }
        }

        if (
            options.autoFill &&
            hasStart &&
            rule.known &&
            rule.typical_years !== null
        ) {
            var target = start + rule.typical_years;
            if (
                target >= minEnd &&
                target <= maxEnd &&
                target <= currentYear
            ) {
                endYear.value = String(target);
            } else {
                endYear.value = "";
            }
        }

        updateYearHint(rule);
    }

    function validateEducationYears() {
        if (!startYear || !endYear) {
            return true;
        }
        var startRaw = startYear.value;
        var endRaw = endYear.value;
        var start = parseInt(startRaw, 10);
        var end = parseInt(endRaw, 10);
        var message = "";

        if (!startRaw && endRaw) {
            message =
                "Start year is required when an end year is entered.";
        } else if (startRaw) {
            if (isNaN(start)) {
                message = "Enter a valid start year.";
            } else if (start < FIRST_EDUCATION_YEAR) {
                message =
                    "Start year must be " +
                    FIRST_EDUCATION_YEAR +
                    " or later.";
            } else if (start > currentYear) {
                message =
                    "Start year cannot be in the future (latest is " +
                    currentYear +
                    ").";
            } else if (endRaw) {
                if (isNaN(end)) {
                    message = "Enter a valid end year.";
                } else if (end > currentYear) {
                    message =
                        "A completed course cannot end after " +
                        currentYear +
                        ". Choose Present / pursuing if the course " +
                        "is not finished.";
                } else if (end < start) {
                    message = "End year cannot be before start year.";
                } else {
                    var rule = getDegreeRule(
                        degreeInput ? degreeInput.value : ""
                    );
                    var duration = end - start;
                    if (
                        duration < rule.min_years ||
                        duration > rule.max_years
                    ) {
                        var earliest = start + rule.min_years;
                        var latest = start + rule.max_years;
                        if (rule.known) {
                            message =
                                rule.label +
                                " duration must be between " +
                                rule.min_years +
                                " and " +
                                rule.max_years +
                                " years (end year between " +
                                earliest +
                                " and " +
                                latest +
                                "; typical " +
                                rule.typical_years +
                                " years).";
                        } else {
                            message =
                                "For an unknown degree, the course " +
                                "duration must be between " +
                                rule.min_years +
                                " and " +
                                rule.max_years +
                                " years (end year between " +
                                earliest +
                                " and " +
                                latest +
                                ").";
                        }
                    }
                }
            }
        }

        setYearError(message);
        return !message;
    }

    if (degreeInput) {
        degreeInput.addEventListener("change", function () {
            var newDegree = degreeInput.value.trim();
            var degreeChanged = newDegree !== lastDegreeValue;
            lastDegreeValue = newDegree;
            refreshFieldForDegree(degreeChanged);
            fetchSuggestedField(newDegree);
            setYearError("");
            updateYearState({ autoFill: true });
        });
        degreeInput.addEventListener("input", function () {
            updateYearHint(getDegreeRule(degreeInput.value));
        });
    }

    if (degreeInput && fieldInput) {
        fieldInput.disabled = !degreeInput.value.trim();
        lastDegreeValue = degreeInput.value.trim();
        if (fieldIsOther()) {
            fieldOtherInput.value = "1";
        }
    }

    if (startYear) {
        startYear.addEventListener("change", function () {
            setYearError("");
            updateYearState({ autoFill: true });
        });
        disableFutureStartOptions();
    }

    if (startYear || endYear) {
        updateYearState({ autoFill: false, clearInvalid: false });
    }

    form.addEventListener("submit", function (event) {
        if (!validateEducationYears()) {
            event.preventDefault();
        }
    });
})();
