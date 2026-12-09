/*
====================================================================
Interface Filter Draft (Ingoing/Outgoing)
====================================================================
The unsaved changes are kept on the server, like on the rules page. The filter rows and the editor's selected
list are rendered from the draft, so the page only posts the user's actions.
*/

function toggleInterfaceFilterEnabled(button) {
    if (!button.dataset.toggleUrl) return;

    // Disabled until the table is refreshed, so a double-click can't send two toggles that overwrite each other.
    button.disabled = true;
    postDraftAction(button.dataset.toggleUrl, document.getElementById("interfaces-table"));
}

// Stages the editor's selected filters: their ids in order with enabled ("3:true,7:false"),
// and the ones the user dragged, whose sequence change is shown. The editor stays open if staging fails.
async function applyInterfaceRowFilterSelection(button) {
    const selectedList = button.closest(".draggable-modal")?.querySelector(".membership-list-selected");
    if (!selectedList || !button.dataset.stageUrl) return;

    const items = Array.from(selectedList.querySelectorAll(".membership-list-item"));
    const body = new URLSearchParams({
        filters: items.map((item) => `${item.dataset.id}:${item.dataset.enabled !== "false"}`).join(","),
        moved: items.filter((item) => item.dataset.moved === "true").map((item) => item.dataset.id).join(","),
    });

    button.disabled = true;
    const succeeded = await postDraftAction(
        button.dataset.stageUrl, document.getElementById("interfaces-table"), body
    );

    if (succeeded) {
        const modalContainer = document.getElementById("modal-container");
        if (modalContainer) modalContainer.innerHTML = "";
    } else {
        button.disabled = false;
    }
}


/*
====================================================================
Generate Config For Interface
====================================================================
*/

async function handleGenerateConfig(interfaceId) {
    const response = await fetch(`/devices/interfaces/${interfaceId}/check-config/`, {
        method: "GET",
        headers: {
            "X-Requested-With": "XMLHttpRequest"
        }
    });

    // Error handling for non-OK responses
    if (!response.ok) {
        throw new Error(`Config check failed with status ${response.status}`);
    }

    const data = await response.json();

    // Error case: If the response is not ok, show an error modal
    if (data.errors && data.errors.length > 0) {
        showConfigResultModal({
            title: "Error generating config",
            errors: data.errors,
            warnings: data.warnings || [],
            allowCancel: false,
            onConfirm: null
        });
        return;
    }
    // Warning case: If there are warnings, show a warning modal
    if (data.warnings && data.warnings.length > 0) {
        showConfigResultModal({
            title: "Warnings while generating config",
            errors: [],
            warnings: data.warnings,
            allowCancel: true,
            onConfirm: () => {
                if (data.download_url) {
                    window.location.href = data.download_url;
                }
            }
        });
        return;
    }
    // Success case: If there are no errors or warnings, proceed to download the config
    if (data.can_download && data.download_url) {
        window.location.href = data.download_url;
    }
}

function showConfigResultModal({ title, errors = [], warnings = [], allowCancel = false, onConfirm = null }) {
    // Link the modal elements
    const modal = document.getElementById("config-result-modal");
    const titleEl = document.getElementById("config-result-modal-title");
    const bodyEl = document.getElementById("config-result-modal-body");
    const confirmBtn = document.getElementById("config-result-modal-confirm");
    const cancelBtn = document.getElementById("config-result-modal-cancel");

    titleEl.textContent = title; // TextContent is safer than innerHTML to avoid XSS vulnerabilities
    bodyEl.innerHTML = ""; // Clear previous content

    // Display errors if any
    if (errors.length > 0) {
        const errorsHeader = document.createElement("h4");
        errorsHeader.textContent = "Errors";
        bodyEl.appendChild(errorsHeader);

        const errorsList = document.createElement("ul");
        errors.forEach((errorText) => {
            const li = document.createElement("li"); // Create a new list item for each error
            li.textContent = errorText;
            errorsList.appendChild(li);
        });
        bodyEl.appendChild(errorsList); // Append the list of errors to the modal body
    }

    // Display warnings if any
    if (warnings.length > 0) {
        const warningsHeader = document.createElement("h4");
        warningsHeader.textContent = "Warnings";
        bodyEl.appendChild(warningsHeader);

        const warningsList = document.createElement("ul");
        warnings.forEach((warningText) => {
            const li = document.createElement("li"); // Create a new list item for each warning
            li.textContent = warningText;
            warningsList.appendChild(li);
        });
        bodyEl.appendChild(warningsList); // Append the list of warnings to the modal body
    }

    cancelBtn.style.display = allowCancel ? "inline-block" : "none"; // Display the cancel button based if the allowCancel flag is true

    confirmBtn.onclick = () => {
        closeConfigResultModal();
        if (typeof onConfirm === "function") {
            onConfirm();
        }
    };

    cancelBtn.onclick = () => {
        closeConfigResultModal();
    };

    modal.hidden = false;
}

function closeConfigResultModal() {
    const modal = document.getElementById("config-result-modal");
    if (!modal) return;

    modal.hidden = true;
}

function handleGenerateConfigButtonClick(event) {
    const button = event.target.closest(".generate-config-btn");
    if (!button) return;

    // Set by the server from the user's interface filter draft, and rendered again with each table refresh.
    if (button.dataset.hasUnsavedChanges === "true") {
        const proceed = confirm(
            "You have unsaved filter changes. Generate ACL anyway without saving?"
        );
        if (!proceed) return;
    }

    const interfaceId = button.dataset.interfaceId;
    if (!interfaceId) return;

    handleGenerateConfig(interfaceId).catch((error) => {
        showConfigResultModal({
            title: "Error generating config",
            errors: ["An unexpected error occurred while checking config generation."],
            warnings: [],
            allowCancel: false,
            onConfirm: null
        });
        console.error(error);
    });
}

/*
====================================================================
Event Listeners
====================================================================
*/

document.addEventListener("click", handleGenerateConfigButtonClick);
