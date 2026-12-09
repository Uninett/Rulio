/*
====================================================================
Set Z-Index for Modals
====================================================================
*/

let modalZIndexCounter = 1000;

function getNextModalZIndex() {
    modalZIndexCounter += 1;
    return modalZIndexCounter;
}

function bringModalToFront(modal) {
    if (!modal) return;
    const next = getNextModalZIndex();
    modal.style.zIndex = next;
}

/*
====================================================================
Modal
====================================================================
*/

function closeModal(event = null) {
    if (event && event.target !== event.currentTarget) return;

    const shouldClose = confirm("Are you sure you want to cancel? \n Your changes will be lost.");
    if (!shouldClose) return;

    document.getElementById("modal-container").innerHTML = "";
}

// htmx doesn't swap 4xx/5xx responses by default, so a failed save in a modal looked like the Save button did nothing.
// The error is shown in the open form instead. The response isn't swapped in, because create forms target the table
// (e.g. beforeend on #devices-table), and keeping the open form also keeps everything the user entered.
document.body.addEventListener("htmx:beforeSwap", (event) => {
    // beforeSwap fires on the swap target, so the form that sent the request is read from requestConfig.
    const form = event.detail.requestConfig?.elt;
    if (event.detail.xhr.status < 400 || !form?.matches?.("form.modal-form")) return;

    // Uses the error message from the server's error modal, a plain-text error, or a general message.
    const response = event.detail.serverResponse || "";
    const responseError = new DOMParser().parseFromString(response, "text/html").querySelector(".form-error");
    const isPlainText = response && !response.trimStart().startsWith("<");
    const message = responseError?.textContent.trim() || (isPlainText ? response : "Could not save changes. Please try again.");

    showModalFormError(form, message);
});

// Shows an error message next to the modal's buttons, where the server renders it, replacing any earlier error.
function showModalFormError(form, message) {
    const container = form.querySelector(".modal-actions-center");
    if (!container) {
        alert(message);
        return;
    }

    let error = container.querySelector(".form-error");
    if (!error) {
        error = document.createElement("p");
        error.className = "form-error";
        container.appendChild(error);
    }
    error.textContent = message;
}

function closeModalAndRefresh(url, target) {
    const modalContainer = document.getElementById("modal-container");
    if (modalContainer) {
        modalContainer.innerHTML = "";
    }

    refreshContent(url, target);
}

// Reloads the page content behind the modals, keeping the table's scroll position and expanded rows.
function refreshContent(url, target) {
    if (!url || !target) return;

    const refreshTarget = document.querySelector(target);
    // The target only exists on its own page, e.g. #objects-content is missing when a submodal is opened elsewhere.
    if (!refreshTarget) return;

    let savedScrollTop = 0;
    const scrollContainer = refreshTarget.querySelector(".table-container");
    if (scrollContainer) {
        savedScrollTop = scrollContainer.scrollTop;
    }

    // Remembers which rows were expanded, so they can be expanded again after the refresh.
    const expandedRowIds = Array.from(refreshTarget.querySelectorAll("tr.expanded-row[id^='row-']"))
        .map((row) => row.id.slice("row-".length));

    // Waits for htmx to finish settling. Before that, htmx temporarily gives new elements the attributes of old
    // elements with the same id, and then restores the new ones, which would collapse rows expanded any earlier.
    const restoreTableState = (event) => {
        const updatedTarget = document.querySelector(target);
        if (!updatedTarget || event.detail.target !== updatedTarget) return;
        document.body.removeEventListener("htmx:afterSettle", restoreTableState);

        // Re-expands the rows that were open before the refresh. Rows that no longer exist are skipped by expandRow.
        expandedRowIds.forEach((rowId) => {
            const detailsRow = document.getElementById(`details-${rowId}`);
            if (detailsRow && detailsRow.style.display !== "table-row") {
                expandRow(rowId);
            }
        });

        const updatedScrollContainer = updatedTarget.querySelector(".table-container");
        if (updatedScrollContainer) {
            updatedScrollContainer.scrollTop = savedScrollTop;
        }
    };
    document.body.addEventListener("htmx:afterSettle", restoreTableState);

    htmx.ajax("GET", url, {
        target: target,
        swap: "innerHTML"
    });
}

/*
====================================================================
Draggable Modal
====================================================================
*/

const draggableModalState = {
    activeDrag: null,
    suppressBackdropClick: false
};

function closeThisModal(button) {
    const modal = button.closest(".draggable-modal");
    if (!modal) return;

    const isDeviceInterfaceModal = modal.querySelector(".device-interface-manager");
    const isDeviceFormModal = modal.querySelector("#device-interface-field-input");
    modal.remove();

    // The interface window belongs to the device form, so it is closed together with the device submodal.
    if (isDeviceFormModal) {
        document.querySelectorAll("#submodal-container .device-interface-manager").forEach((manager) => {
            manager.closest(".draggable-modal")?.remove();
        });
    }

    if (isDeviceInterfaceModal) {
        setDeviceFormSubmitDisabled(false);
    }

    updateCreateItemButtons();
}

// Submodals belong to the form that is open in the main modal, so they are closed when the main modal changes type.
// Otherwise e.g. a "Create new device" submodal would stay open next to a new device form in the main modal.
function closeAllSubmodals() {
    const container = document.getElementById("submodal-container");
    if (container) container.innerHTML = "";
}

// Only one "Create new ..." submodal can be open at a time, so the button is disabled while one is open.
function updateCreateItemButtons() {
    const isOpen = Boolean(document.querySelector('#submodal-container [id$="-create-item-submodal"]'));

    document.querySelectorAll(".btn-create-new-object").forEach((button) => {
        button.disabled = isOpen;
        button.title = isOpen ? "Close the open window first." : "";
    });
}

// Disables the button right away, so a double click can't open two submodals before the first one has loaded.
document.body.addEventListener("htmx:beforeRequest", (event) => {
    if (event.detail.elt?.matches?.(".btn-create-new-object")) event.detail.elt.disabled = true;
});

// Re-checks after every swap (the submodal opened, or was saved and closed) and after a failed request.
document.body.addEventListener("htmx:afterSettle", updateCreateItemButtons);
document.body.addEventListener("htmx:afterRequest", (event) => {
    if (!event.detail.successful) updateCreateItemButtons();
});


function makeModalDraggable(modal, header) {
    if (!modal || !header || header.dataset.dragBound === "true") return;
    header.dataset.dragBound = "true";

    bringModalToFront(modal);

    header.addEventListener("mousedown", function (e) {
        if (e.button !== 0) return;

        bringModalToFront(modal);

        e.preventDefault();
        e.stopPropagation();

        const rect = modal.getBoundingClientRect();

        draggableModalState.activeDrag = {
            modal,
            offsetX: e.clientX - rect.left,
            offsetY: e.clientY - rect.top
        };

        modal.style.left = `${rect.left}px`;
        modal.style.top = `${rect.top}px`;
        modal.style.transformOrigin = "top left";
        modal.style.transform = "scale(var(--modal-scale, 1))";

        document.body.style.userSelect = "none";
    });

    header.addEventListener("click", function (e) {
        e.stopPropagation();
        bringModalToFront(modal);
    });

    modal.addEventListener("mousedown", function () {
        bringModalToFront(modal);
    });
}
function initDraggableModals() {
    document.querySelectorAll(".draggable-modal").forEach((modal) => {
        const header = modal.querySelector(".draggable-modal-header");
        makeModalDraggable(modal, header);
    });
}

function handleModalMouseMove(e) {
    if (!draggableModalState.activeDrag) return;

    const { modal, offsetX, offsetY } = draggableModalState.activeDrag;

    const newLeft = e.clientX - offsetX;
    const newTop = e.clientY - offsetY;

    modal.style.left = `${newLeft}px`;
    modal.style.top = `${newTop}px`;

    draggableModalState.suppressBackdropClick = true;
}

function handleModalMouseUp() {
    if (!draggableModalState.activeDrag) return;

    draggableModalState.activeDrag = null;
    document.body.style.userSelect = "";

    setTimeout(() => {
        draggableModalState.suppressBackdropClick = false;
    }, 0);
}

function handleBackdropClickSuppression(e) {
    if (!draggableModalState.suppressBackdropClick) return;

    const backdrop = e.target.closest(".modal-backdrop");
    if (backdrop) {
        e.preventDefault();
        e.stopPropagation();
    }
}

document.addEventListener("mousemove", handleModalMouseMove);
document.addEventListener("mouseup", handleModalMouseUp);
document.addEventListener("click", handleBackdropClickSuppression, true);
document.addEventListener("DOMContentLoaded", initDraggableModals);
document.body.addEventListener("htmx:afterSwap", initDraggableModals);
