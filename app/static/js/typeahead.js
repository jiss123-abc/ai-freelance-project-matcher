(function () {
    "use strict";

    var MIN_QUERY_LENGTH = 2;
    var DEBOUNCE_MS = 250;
    var MAX_RESULTS = 10;
    var menuCounter = 0;

    function queryText(input, multi) {
        var value = input.value || "";
        if (multi) {
            var commaIndex = value.lastIndexOf(",");
            if (commaIndex !== -1) {
                value = value.slice(commaIndex + 1);
            }
        }
        return value.trim();
    }

    function applySuggestion(input, multi, value) {
        if (!multi) {
            input.value = value;
            return;
        }

        var current = input.value || "";
        var commaIndex = current.lastIndexOf(",");
        var prefix = "";
        if (commaIndex !== -1) {
            var before = current.slice(0, commaIndex + 1).trim();
            prefix = before ? before + " " : "";
        }
        input.value = prefix + value;
    }

    function toItem(raw) {
        if (typeof raw === "string") {
            return {
                value: raw,
                label: raw,
                custom: false,
                other: false,
            };
        }
        if (raw && typeof raw === "object") {
            var value = raw.value || raw.label || "";
            return {
                value: value,
                label: raw.label || value,
                custom: Boolean(raw.custom),
                other: Boolean(raw.other),
            };
        }
        return null;
    }

    function setUpTypeahead(input) {
        var category = input.dataset.autocomplete;
        if (!category) {
            return;
        }

        var suggestionsUrl =
            input.dataset.suggestionsUrl || "/api/suggestions";
        var multi = input.dataset.multi === "true";
        var showOnFocus = input.dataset.showOnFocus === "true";
        var degreeSource = input.dataset.degreeSource || "";
        var minQueryLength = MIN_QUERY_LENGTH;
        var datasetMinQueryLength = parseInt(
            input.dataset.minQueryLength || "",
            10
        );
        if (
            !isNaN(datasetMinQueryLength) &&
            datasetMinQueryLength >= 0
        ) {
            minQueryLength = datasetMinQueryLength;
        }

        var wrapper = document.createElement("div");
        wrapper.className = "position-relative";
        input.parentNode.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        menuCounter += 1;
        var menu = document.createElement("div");
        menu.id = "suggestions-menu-" + menuCounter;
        menu.className =
            "list-group position-absolute start-0 end-0 shadow-sm";
        menu.style.zIndex = "1000";
        menu.style.maxHeight = "240px";
        menu.style.overflowY = "auto";
        menu.hidden = true;
        menu.setAttribute("role", "listbox");
        wrapper.appendChild(menu);

        input.setAttribute("role", "combobox");
        input.setAttribute("aria-autocomplete", "list");
        input.setAttribute("aria-controls", menu.id);
        input.setAttribute("aria-expanded", "false");
        input.setAttribute("autocomplete", "off");

        var results = [];
        var activeIndex = -1;
        var debounceTimer = null;
        var controller = null;
        var requestNumber = 0;

        function closeMenu() {
            menu.hidden = true;
            menu.textContent = "";
            results = [];
            activeIndex = -1;
            input.setAttribute("aria-expanded", "false");
            input.removeAttribute("aria-activedescendant");
        }

        function cancelPending() {
            if (debounceTimer) {
                clearTimeout(debounceTimer);
                debounceTimer = null;
            }
            requestNumber += 1;
            if (controller) {
                controller.abort();
                controller = null;
            }
        }

        function setActive(index) {
            activeIndex = index;
            Array.prototype.forEach.call(
                menu.children,
                function (option, optionIndex) {
                    var active = optionIndex === index;
                    option.classList.toggle("active", active);
                    option.setAttribute(
                        "aria-selected",
                        String(active)
                    );
                }
            );
            if (index >= 0 && menu.children[index]) {
                input.setAttribute(
                    "aria-activedescendant",
                    menu.children[index].id
                );
            } else {
                input.removeAttribute("aria-activedescendant");
            }
        }

        function choose(item) {
            if (!item) {
                return;
            }
            if (item.other) {
                if (!multi) {
                    input.value = "";
                }
                closeMenu();
                input.dispatchEvent(
                    new CustomEvent("typeahead:select", {
                        bubbles: true,
                        detail: { value: "", other: true },
                    })
                );
                input.dispatchEvent(
                    new Event("change", { bubbles: true })
                );
                input.focus();
                return;
            }
            applySuggestion(input, multi, item.value);
            closeMenu();
            input.dispatchEvent(
                new CustomEvent("typeahead:select", {
                    bubbles: true,
                    detail: {
                        value: item.value,
                        other: false,
                    },
                })
            );
            input.dispatchEvent(new Event("change", { bubbles: true }));
            input.focus();
        }

        function render(rawItems) {
            var items = [];
            rawItems.forEach(function (raw) {
                var item = toItem(raw);
                if (item) {
                    items.push(item);
                }
            });
            results = items.slice(0, MAX_RESULTS);
            menu.textContent = "";
            activeIndex = -1;
            if (!results.length) {
                closeMenu();
                return;
            }

            results.forEach(function (item, index) {
                var option = document.createElement("button");
                option.type = "button";
                option.id = menu.id + "-option-" + index;
                option.className =
                    "list-group-item list-group-item-action";
                if (item.custom) {
                    option.classList.add("text-primary");
                }
                option.setAttribute("role", "option");
                option.setAttribute("aria-selected", "false");
                option.textContent = item.label;
                option.addEventListener("mousedown", function (event) {
                    event.preventDefault();
                });
                option.addEventListener("click", function () {
                    choose(item);
                });
                menu.appendChild(option);
            });

            menu.hidden = false;
            input.setAttribute("aria-expanded", "true");
        }

        function customInstitutionItem(query, currentItems) {
            if (category !== "institution") {
                return null;
            }
            var typed = (query || "").trim();
            if (!typed) {
                return null;
            }
            var typedKey = typed.toLocaleLowerCase();
            var exists = (currentItems || []).some(function (item) {
                return (
                    item.value.trim().toLocaleLowerCase() === typedKey
                );
            });
            if (exists) {
                return null;
            }
            return {
                value: typed,
                label: "Add '" + typed + "'",
                custom: true,
                other: false,
            };
        }

        function normalizeLookup(value) {
            var text = (value || "").toString();
            if (text.normalize) {
                text = text
                    .normalize("NFKD")
                    .replace(/[\u0300-\u036f]/g, "");
            }
            return text.toLowerCase();
        }

        function isListedDegree(value) {
            var element = document.getElementById(
                "degree-field-data"
            );
            if (!element) {
                return true;
            }
            try {
                var parsed = JSON.parse(
                    element.textContent || "{}"
                );
                if (!parsed || typeof parsed !== "object") {
                    return false;
                }
                var keys = {};
                Object.keys(parsed).forEach(function (key) {
                    keys[normalizeLookup(key)] = true;
                });
                return Object.prototype.hasOwnProperty.call(
                    keys,
                    normalizeLookup((value || "").trim())
                );
            } catch (error) {
                return false;
            }
        }

        function otherFieldItem() {
            if (category !== "field_of_study" || !degreeSource) {
                return null;
            }
            if (input.disabled) {
                return null;
            }
            var degreeInput = document.getElementById(degreeSource);
            var degreeValue = degreeInput
                ? degreeInput.value.trim()
                : "";
            if (!degreeValue || !isListedDegree(degreeValue)) {
                return null;
            }
            return {
                value: "",
                label: "Other (type it)",
                custom: true,
                other: true,
            };
        }

        function buildRequestUrl(query, options) {
            var requestUrl =
                suggestionsUrl +
                "?category=" +
                encodeURIComponent(category) +
                "&q=" +
                encodeURIComponent(query);
            if (options.showAll) {
                requestUrl += "&show_all=1";
            }
            if (degreeSource) {
                var degreeInput = document.getElementById(degreeSource);
                var degreeValue = degreeInput
                    ? degreeInput.value.trim()
                    : "";
                if (degreeValue) {
                    requestUrl +=
                        "&degree=" + encodeURIComponent(degreeValue);
                }
            }
            return requestUrl;
        }

        function fetchSuggestions(query, options) {
            options = options || {};
            if (!options.showAll && query.length < minQueryLength) {
                closeMenu();
                return;
            }

            cancelPending();
            requestNumber += 1;
            var currentRequest = requestNumber;
            controller =
                typeof AbortController !== "undefined"
                    ? new AbortController()
                    : null;

            fetch(buildRequestUrl(query, options), {
                method: "GET",
                headers: { Accept: "application/json" },
                credentials: "same-origin",
                signal: controller ? controller.signal : undefined,
            })
                .then(function (response) {
                    if (!response.ok) {
                        throw new Error("Suggestion request failed");
                    }
                    return response.json();
                })
                .then(function (data) {
                    if (currentRequest !== requestNumber) {
                        return;
                    }
                    if (queryText(input, multi) !== query) {
                        return;
                    }
                    var items = Array.isArray(data.results)
                        ? data.results.slice()
                        : [];
                    var custom = customInstitutionItem(query, items);
                    if (custom) {
                        items = items.slice(
                            0,
                            Math.max(0, MAX_RESULTS - 1)
                        );
                        items.push(custom);
                    }
                    var otherField = otherFieldItem();
                    if (otherField) {
                        items = items.slice(
                            0,
                            Math.max(0, MAX_RESULTS - 1)
                        );
                        items.push(otherField);
                    }
                    render(items);
                })
                .catch(function (error) {
                    if (error && error.name === "AbortError") {
                        return;
                    }
                    if (currentRequest === requestNumber) {
                        closeMenu();
                    }
                });
        }

        input.addEventListener("input", function () {
            cancelPending();
            var query = queryText(input, multi);
            if (query.length < minQueryLength) {
                if (category === "institution" && query.length > 0) {
                    render([customInstitutionItem(query, [])]);
                } else {
                    closeMenu();
                }
                return;
            }
            debounceTimer = setTimeout(function () {
                fetchSuggestions(query);
            }, DEBOUNCE_MS);
        });

        input.addEventListener("focus", function () {
            if (!showOnFocus) {
                return;
            }
            var query = queryText(input, multi);
            cancelPending();
            fetchSuggestions(query, { showAll: true });
        });

        input.addEventListener("keydown", function (event) {
            if (event.key === "ArrowDown") {
                if (menu.hidden || !results.length) {
                    return;
                }
                event.preventDefault();
                setActive((activeIndex + 1) % results.length);
            } else if (event.key === "ArrowUp") {
                if (menu.hidden || !results.length) {
                    return;
                }
                event.preventDefault();
                var nextIndex =
                    activeIndex <= 0
                        ? results.length - 1
                        : activeIndex - 1;
                setActive(nextIndex);
            } else if (event.key === "Enter") {
                if (
                    !menu.hidden &&
                    activeIndex >= 0 &&
                    results[activeIndex]
                ) {
                    event.preventDefault();
                    choose(results[activeIndex]);
                }
            } else if (event.key === "Escape") {
                if (!menu.hidden) {
                    event.preventDefault();
                    closeMenu();
                }
            }
        });

        input.addEventListener("blur", function () {
            setTimeout(closeMenu, 150);
        });
    }

    document.querySelectorAll("[data-autocomplete]").forEach(
        setUpTypeahead
    );
})();
