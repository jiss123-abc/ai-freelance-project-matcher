(function () {
    "use strict";

    var modal = document.getElementById("confirmActionModal");
    if (!modal) {
        return;
    }

    var form = modal.querySelector("[data-confirm-form]");
    var message = modal.querySelector("[data-confirm-message]");
    var submitButton = modal.querySelector("[data-confirm-submit]");

    if (!form || !message || !submitButton) {
        return;
    }

    modal.addEventListener("show.bs.modal", function (event) {
        var trigger = event.relatedTarget;
        if (!trigger) {
            return;
        }
        var action = trigger.getAttribute("data-confirm-action") || "";
        var text =
            trigger.getAttribute("data-confirm-message") ||
            "Are you sure you want to continue?";
        var variant =
            trigger.getAttribute("data-confirm-variant") || "danger";

        form.setAttribute("action", action);
        message.textContent = text;
        submitButton.disabled = !action;
        submitButton.className =
            "btn btn-" + (variant === "warning" ? "warning" : "danger");
    });
})();
