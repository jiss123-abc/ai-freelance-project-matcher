(function () {
    "use strict";

    var NON_EDITABLE_TYPES = {
        submit: true,
        button: true,
        reset: true,
        image: true,
        file: true
    };

    function elementsOf(form) {
        return Array.prototype.slice.call(form.elements || []);
    }

    function hasEditableControl(form) {
        return elementsOf(form).some(function (element) {
            if (!element.name || element.tagName === "BUTTON") {
                return false;
            }
            if (element.tagName === "INPUT") {
                var type = (element.type || "text").toLowerCase();
                return type !== "hidden" && !NON_EDITABLE_TYPES[type];
            }
            return (
                element.tagName === "SELECT" ||
                element.tagName === "TEXTAREA"
            );
        });
    }

    function encodePair(name, value) {
        return (
            encodeURIComponent(name) +
            "=" +
            encodeURIComponent(value == null ? "" : value)
        );
    }

    function serializeForm(form) {
        var parts = [];
        elementsOf(form).forEach(function (element) {
            if (!element.name || element.name === "csrf_token") {
                return;
            }
            if (element.tagName === "BUTTON") {
                return;
            }
            if (element.tagName === "INPUT") {
                var type = (element.type || "text").toLowerCase();
                if (NON_EDITABLE_TYPES[type]) {
                    return;
                }
                if (type === "checkbox" || type === "radio") {
                    if (element.checked) {
                        parts.push(encodePair(element.name, element.value));
                    }
                    return;
                }
            }
            if (element.tagName === "SELECT" && element.multiple) {
                Array.prototype.forEach.call(
                    element.options,
                    function (option) {
                        if (option.selected) {
                            parts.push(
                                encodePair(
                                    element.name,
                                    option.value
                                )
                            );
                        }
                    }
                );
                return;
            }
            parts.push(encodePair(element.name, element.value));
        });
        return parts.join("&");
    }

    var trackedForms = Array.prototype.slice
        .call(document.forms || [])
        .filter(hasEditableControl)
        .map(function (form) {
            return {
                form: form,
                initial: serializeForm(form)
            };
        });

    function entryFor(form) {
        for (var index = 0; index < trackedForms.length; index += 1) {
            if (trackedForms[index].form === form) {
                return trackedForms[index];
            }
        }
        return null;
    }

    function hasUnsavedChanges() {
        return trackedForms.some(function (entry) {
            return serializeForm(entry.form) !== entry.initial;
        });
    }

    window.addEventListener("submit", function (event) {
        var form = event.target;
        if (!form || form.tagName !== "FORM") {
            return;
        }
        if (event.defaultPrevented) {
            return;
        }
        var entry = entryFor(form);
        if (entry) {
            entry.initial = serializeForm(form);
        }
    });

    window.addEventListener("beforeunload", function (event) {
        if (!hasUnsavedChanges()) {
            return;
        }
        event.preventDefault();
        event.returnValue = "";
    });
})();
