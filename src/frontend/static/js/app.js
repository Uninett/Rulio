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
Toggle Buttons
====================================================================
*/

function handleToggleButtonClick(event) {
    const button = event.target.closest(".btn-toggle");
    if (!button) return;

    const container = button.closest(".tools-toggle");
    if (!container) return;

    container.querySelectorAll(".btn-toggle").forEach((btn) => {
        btn.classList.remove("active");
    });

    button.classList.add("active");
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

const RULE_SELECTOR_CONFIG = {
    source_address: {
        inputId: "rule-source-address-ids",
        summaryId: "rule-source-addresses-summary",
        emptyText: "No source addresses selected.",
    },

    destination_address: {
        inputId: "rule-destination-address-ids",
        summaryId: "rule-destination-addresses-summary",
        emptyText: "No destination addresses selected.",
    },

    source_service: {
        inputId: "rule-source-service-ids",
        summaryId: "rule-source-services-summary",
        emptyText: "No source services selected.",
    },

    destination_service: {
        inputId: "rule-destination-service-ids",
        summaryId: "rule-destination-services-summary",
        emptyText: "No destination services selected.",
    },

    ingoing_filter: {
        inputId: "interface-ingoing-filter-ids",
        summaryId: "interface-ingoing-filters-summary",
        emptyText: "No ingoing filters selected.",
    },

    outgoing_filter: {
        inputId: "interface-outgoing-filter-ids",
        summaryId: "interface-outgoing-filters-summary",
        emptyText: "No outgoing filters selected.",
    },
};


function openRuleSelectorModal(selectorType, url) {
    const config = RULE_SELECTOR_CONFIG[selectorType];

    if (!config) {
        console.error(`Unsupported rule selector type: ${selectorType}`);
        return;
    }

    const existing = document.getElementById(`submodal-${selectorType}`);

    if (existing) {
        existing.style.zIndex = getNextModalZIndex();
        return;
    }

    const selectedInput = document.getElementById(config.inputId);
    const selectedIds = selectedInput?.value || "";

    const separator = url.includes("?") ? "&" : "?";
    const fullUrl = (
        `${url}${separator}selected_ids=${encodeURIComponent(selectedIds)}`
    );

    htmx.ajax("GET", fullUrl, {
        target: "#submodal-container",
        swap: "beforeend",
    });
}


function applyRuleSelectorSelection(selectorType, button) {
    const config = RULE_SELECTOR_CONFIG[selectorType];

    if (!config) {
        console.error(`Unsupported rule selector type: ${selectorType}`);
        return;
    }

    const modal = button.closest(".draggable-modal");

    if (!modal) {
        console.error("Could not find parent selector modal.");
        return;
    }

    const selectedList = modal.querySelector(".membership-list-selected");

    if (!selectedList) {
        console.error("Could not find selected-items list in selector modal.");
        return;
    }

    const selectedItems = Array.from(
        selectedList.querySelectorAll(".membership-list-item")
    );

    const selectedIds = selectedItems.map((item) => item.dataset.id);

    const selectedNames = selectedItems.map((item) => {
        // Prefer explicit data-name if present in the template.
        if (item.dataset.name) {
            return item.dataset.name;
        }

        // Fall back to visible text, excluding the hidden input.
        return item.childNodes[0]?.textContent.trim() || item.textContent.trim();
    });

    const hiddenInput = document.getElementById(config.inputId);
    const summary = document.getElementById(config.summaryId);

    if (!hiddenInput) {
        console.error(
            `Could not find hidden input "${config.inputId}" for ${selectorType}.`
        );
        return;
    }

    if (!summary) {
        console.error(
            `Could not find summary "${config.summaryId}" for ${selectorType}.`
        );
        return;
    }

    // Stores typed IDs, for example:
    // address-1,addressgroup-2
    // service-4,servicegroup-3
    hiddenInput.value = selectedIds.join(",");

    if (selectedNames.length === 0) {
        summary.textContent = config.emptyText;
    } else {
        summary.innerHTML = selectedNames
            .map((name) => `<div>${name}</div>`)
            .join("");
    }

    closeThisModal(button);
}

// Shows only the chosen vendor's platforms in the device form's Type dropdown (the vendor is picked in the form's Platform dropdown).
// The server renders the starting state, so this only runs when the user picks another vendor.
function selectDevicePlatformVendor(vendorSelect) {
    const platformSelect = vendorSelect.form.querySelector('select[name="platform"]');
    const vendorPlatforms = [];

    platformSelect.querySelectorAll("option").forEach((option) => {
        const belongsToVendor = option.dataset.vendor === vendorSelect.value;
        option.hidden = !belongsToVendor;
        option.disabled = !belongsToVendor;
        if (belongsToVendor) vendorPlatforms.push(option);
    });

    // The vendor's first platform is chosen, so a vendor with a single platform needs no second choice.
    platformSelect.value = vendorPlatforms[0]?.value ?? "";
    platformSelect.closest(".form-group").hidden = vendorPlatforms.length <= 1;
}

// Turns the interface table into a JavaScript list of interface objects.
function getDeviceInterfaceDraftFromTable(table) {
    if (!table) return []; // If there is no table, return an empty list.

    // Finds every row in the table body and processes each one. Array.from converts the browser’s list of rows into a normal JavaScript array.
    return Array.from(table.querySelectorAll("tbody tr")).map((row) => {
        const cells = row.querySelectorAll("td");
        const name = cells[0]?.textContent?.trim() || "";
        if (!name) return null; // A row without a name is ignored.

        return {
            id: row.dataset.interfaceId ? Number(row.dataset.interfaceId) : null,
            name,
            description: cells[1]?.textContent?.trim() || "",
            type: cells[2]?.textContent?.trim() || "",
            vrf: cells[3]?.textContent?.trim() || "",
        };
    }).filter(Boolean); // Removes any null results, such as rows with no name.
}

// Getting the current draft on the parent device form.
function getDeviceInterfaceDraftState(form) {
    if (!form) return ""; // If there’s no form, return an empty string.

    // Checks the form’s data-interface-draft value.
    if (form.dataset.interfaceDraft) {
        return form.dataset.interfaceDraft;
    }

    // If the form doesn’t have a draft saved there, it looks for the hidden input named interface_fields.
    const hiddenInput = form.querySelector('input[name="interface_fields"]');

    // If the hidden input has a value, the function copies it onto the form’s dataset and returns it.
    if (hiddenInput && hiddenInput.value) {
        form.dataset.interfaceDraft = hiddenInput.value;
        return hiddenInput.value;
    }

    return ""; // If neither place contains a draft, return an empty string.
}

function setDeviceFormSubmitDisabled(disabled) {
    const form = getDeviceInterfaceParentForm();
    if (!form) return;

    form.querySelectorAll('button[type="submit"], input[type="submit"]').forEach((button) => {
        button.disabled = disabled;
        button.title = disabled ? "Close the interface window before saving the device." : "";
    });
}

// Opening the interface modal
function openDeviceInterfaceModal(button) {
    const form = button.closest("form"); // Finds the device form containing the button.

    // Gets the modal URL from the button’s data-device-interface-url attribute. If there is no URL, stop.
    const url = button.dataset.deviceInterfaceUrl;
    if (!url) return;

    const draftState = getDeviceInterfaceDraftState(form); // Gets the current draft from the parent form, if one exists.

    // Creates URL query parameters and includes the draft under the name interface_fields when there is draft data.
    const params = new URLSearchParams();
    if (draftState) {
        params.set("interface_fields", draftState);
    }

    const fullUrl = params.toString() ? `${url}?${params.toString()}` : url; // If there are query parameters, adds them to the URL. Otherwise, uses the URL as-is.
    setDeviceFormSubmitDisabled(true); // Disable the device form submit button while the interface modal is open.

    // The submodal container can also hold other submodals (e.g. "Create new device" opened from a device group),
    // so the interface window is appended instead of replacing the container's contents.
    // Any interface window that is already open is removed first, so there is never more than one.
    const findInterfaceModal = () =>
        document.querySelector("#submodal-container .device-interface-manager")?.closest(".draggable-modal");
    findInterfaceModal()?.remove();

    // If the interface window didn't open (the request failed), Save is enabled again and the error is shown.
    // Otherwise Save would stay disabled, since it is only re-enabled when the interface window is closed.
    const handleOpenFailure = () => {
        if (findInterfaceModal()) return;
        setDeviceFormSubmitDisabled(false);
        showModalFormError(form, "Could not open the interface window. Please try again.");
    };

    htmx.ajax("GET", fullUrl, {
        target: "#submodal-container",
        swap: "beforeend",
    }).then(handleOpenFailure, handleOpenFailure);
}

// A helper function for finding the device form that contains the hidden interface field.
function getDeviceInterfaceParentForm() {
    // It finds the hidden input, then returns its closest form. If there is no hidden input, it returns null.
    const hiddenInput = document.getElementById("device-interface-field-input");
    return hiddenInput ? hiddenInput.closest("form") : null;
}

// Updates the interface names and count shown in the main device form.
function updateDeviceInterfaceSummaryInParentForm(draftList) {
    // Finds the form; if it isn’t present, there’s nothing to update.
    const parentForm = getDeviceInterfaceParentForm();
    if (!parentForm) return;

    const formContainer = parentForm.querySelector(".device-interfaces-group");
    if (!formContainer) return;

    const summary = formContainer.querySelector(".device-interfaces");
    const emptyState = formContainer.querySelector(".empty-state");

    // If there are no interfaces, show the empty-state message without a (0) counter.
    if (draftList.length === 0) {
        if (summary) {
            summary.remove();
        }

        if (emptyState) {
            emptyState.style.display = "";
        } else {
            const message = document.createElement("p");
            message.className = "empty-state";
            message.textContent = "No interfaces are connected to this device.";
            formContainer.insertBefore(message, formContainer.querySelector("button"));
        }

        return;
    }

    // There are interfaces, so hide the empty-state message.
    if (emptyState) {
        emptyState.style.display = "none";
    }

    // Create the names/count paragraph if it doesn't already exist.
    const wrapper = summary || document.createElement("p");
    wrapper.className = "device-interfaces";

    let namesEl = wrapper.querySelector(".device-interface-names");
    if (!namesEl) {
        namesEl = document.createElement("span");
        namesEl.className = "device-interface-names";
        wrapper.appendChild(namesEl);
    }

    let countEl = wrapper.querySelector(".device-interface-count");
    if (!countEl) {
        countEl = document.createElement("span");
        countEl.className = "device-interface-count";
        wrapper.appendChild(document.createTextNode(" "));
        wrapper.appendChild(countEl);
    }

    // Display the interface names and their count.
    namesEl.textContent = draftList.map((entry) => entry.name).join(", ");
    countEl.textContent = `(${draftList.length})`;

    // Add the paragraph before the Manage button if it was just created.
    if (!summary) {
        formContainer.insertBefore(wrapper, formContainer.querySelector("button"));
    }
}

// Checks for unsaved interfaces
function hasUnaddedInterfaceInput(button) {
    const modal = button.closest(".draggable-modal"); // Find the interface modal containing the clicked button.
    const table = modal?.querySelector(".device-interface-table"); // Find the interface table inside that modal.
    if (!table) return false;

    // Check the Name, Description, Type, and VRF inputs. Return true if at least one contains non-whitespace text.
    return [
        "#new-interface-name",
        "#new-interface-description",
        "#new-interface-type",
        "#new-interface-vrf",
    ].some((selector) => Boolean(table.querySelector(selector)?.value.trim()));
}

// Shows a warning if the user has typed interface values but has not added them to the table.
function warnAboutUnaddedInterfaceInput(button) {
    if (!hasUnaddedInterfaceInput(button)) return false; // No unadded values means there is nothing to warn about.

    alert("You have unsaved interface changes. Press the + button to add them before continuing.");
    return true;
}

// Handles clicking Cancel in the interface modal.
function cancelDeviceInterfaceModal(button) {
    closeThisModal(button);
}

// Applying the modal changes to the parent form
function applyDeviceInterfaceSelection(button) {
    if (warnAboutUnaddedInterfaceInput(button)) return; // If there are unadded values, show the warning and stop.

    // Finds the modal containing the clicked button. If there isn’t one, stop.
    const modal = button.closest(".draggable-modal");
    if (!modal) return;

    // Finds the modal’s interface table and converts its rows into a list of interface objects.
    const table = modal.querySelector(".device-interface-table");
    const draftList = getDeviceInterfaceDraftFromTable(table);

    // Finds the main device form. If there’s no parent form, close the modal and stop.
    const parentForm = getDeviceInterfaceParentForm();

    if (!parentForm) {
        closeThisModal(button);
        return;
    }

    // Finds the hidden field that will hold the interface list. If the field doesn’t exist, the code creates one and adds it to the form.
    let hiddenInput = parentForm.querySelector('input[name="interface_fields"]');
    if (!hiddenInput) {
        hiddenInput = document.createElement("input");
        hiddenInput.type = "hidden";
        hiddenInput.name = "interface_fields";
        parentForm.appendChild(hiddenInput);
    }

    const draftValue = JSON.stringify(draftList); // Converts the JavaScript list into a JSON string.
    hiddenInput.value = draftValue; // Stores the draft in the hidden input, so it is included when the device form is submitted.
    parentForm.dataset.interfaceDraft = draftValue; // Stores the draft in the form’s dataset, so the modal-opening code can access it next time.

    // Updates the names and count on the parent form, then closes the modal.
    updateDeviceInterfaceSummaryInParentForm(draftList);
    closeThisModal(button);
}

// Adding an interface row
function addDeviceInterfaceRow(button) {
    // Finds the table and its body. If the table body isn’t available, stop.
    const table = button.closest(".device-interface-table");
    const tbody = table?.querySelector("tbody");
    if (!tbody) return;

    const nameInput = table.querySelector("#new-interface-name");
    const descriptionInput = table.querySelector("#new-interface-description");
    const typeInput = table.querySelector("#new-interface-type");
    const vrfInput = table.querySelector("#new-interface-vrf");

    // If no name was entered, or an interface in the table already has the name, show a message and don’t add a row.
    // Interface names must be unique per device, so a duplicate would only fail later, when the device is saved.
    const name = nameInput?.value.trim() || "";
    const existingNames = Array.from(tbody.querySelectorAll("tr")).map((row) => row.cells[0]?.textContent.trim());
    const nameError = !name
        ? "Interface name is required."
        : existingNames.includes(name)
            ? "An interface with this name already exists."
            : "";

    if (nameError) {
        nameInput?.setCustomValidity(nameError);
        nameInput?.reportValidity();
        nameInput?.focus();
        // Clears the message once the name is changed, so the input isn't left marked as invalid.
        nameInput?.addEventListener("input", () => nameInput.setCustomValidity(""), { once: true });
        return;
    }

    nameInput?.setCustomValidity("");

    const row = document.createElement("tr");
    const fields = [
        name,
        descriptionInput?.value.trim() || "",
        typeInput?.value.trim() || "",
        vrfInput?.value.trim() || "",
    ];

    fields.forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = value;
        cell.title = value;
        row.appendChild(cell);
    });

    const actionCell = document.createElement("td");
    actionCell.className = "device-interface-actions-column";

    // Adds a delete button and appends the row to the table
    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "actions-btn device-interface-icon-button device-interface-delete-button";
    deleteButton.setAttribute("aria-label", "Delete interface");
    deleteButton.setAttribute("title", "Delete interface");
    deleteButton.innerHTML = '<img class="btn-icon actions-icon" src="/static/images/delete.svg" alt="" aria-hidden="true">';
    deleteButton.setAttribute("onclick", "removeDeviceInterfaceRow(this)");
    actionCell.appendChild(deleteButton);
    row.appendChild(actionCell);
    tbody.appendChild(row);

    // Clears the four inputs so the user can enter another interface.
    if (nameInput) nameInput.value = "";
    if (descriptionInput) descriptionInput.value = "";
    if (typeInput) typeInput.value = "";
    if (vrfInput) vrfInput.value = "";

    nameInput?.focus(); // Moves focus back to the name field so the next interface can be typed right away.
}

// Remove an interface row
function removeDeviceInterfaceRow(button) {
    // Finds the table row containing the clicked delete button and removes it from the page.
    const row = button.closest("tr");
    if (row) row.remove();
}

/*
====================================================================
Draft Actions (Hide Differences / Discard / Save)
====================================================================
Shared by the pages that include partials/_draftActions.html.
*/

// Whether unsaved changes are highlighted. Kept across table refreshes, so the choice stays after each edit.
let showingDifferences = true;

function updateDraftActionButtons(hasChanges) {
    document.querySelectorAll(".draft-save-btn, .draft-discard-btn").forEach((btn) => {
        btn.disabled = !hasChanges;
    });
}

// Updates the buttons and tables to showingDifferences. Also run after a draft table is refreshed.
function applyDifferencesVisibility() {
    document.querySelectorAll(".draft-diff-btn").forEach((btn) => {
        btn.classList.toggle("active", showingDifferences);
        btn.textContent = showingDifferences ? "Hide Differences" : "Show Differences";
    });

    document.querySelectorAll(".draft-table").forEach((table) => {
        table.classList.toggle("diff-hidden", !showingDifferences);
    });
}

function toggleDifferences(button) {
    showingDifferences = !showingDifferences;
    applyDifferencesVisibility();

    // The interface filter rows are drawn in JS, so they are drawn again with or without the differences.
    if (document.querySelector("[data-interface-filter-list]")) {
        renderInterfaceFilterRow("in");
        renderInterfaceFilterRow("out");
    }
}

// Reloads the page content around a table body from its data-content-url, keeping the scroll position.
function refreshDraftTableContent(tableBody) {
    if (!tableBody) {
        console.warn("Draft table body not found, check the button's data-draft-table.");
        return;
    }

    const contentUrl = tableBody.dataset.contentUrl;
    if (!contentUrl) return;

    // The page's content root, e.g. #rules-content or #filters-content.
    const contentRoot = tableBody.closest("[id$='-content']");
    if (!contentRoot) return;

    let savedScrollTop = 0;
    const scrollContainer = contentRoot.querySelector(".table-container");
    if (scrollContainer) {
        savedScrollTop = scrollContainer.scrollTop;
    }

    htmx.ajax("GET", contentUrl, {
        target: contentRoot,
        swap: "innerHTML",
    }).then(() => {
        const updatedScrollContainer = contentRoot.querySelector(".table-container");
        if (updatedScrollContainer) {
            updatedScrollContainer.scrollTop = savedScrollTop;
        }
    });
}

// Pages whose draft is kept on the server post each action, then refresh the table to show the new draft.
async function postDraftAction(url, tableBody) {
    try {
        const response = await fetch(url, {
            method: "POST",
            headers: { "X-CSRFToken": getCsrfToken() },
        });

        if (!response.ok) {
            alert(await response.text());
        }
    } catch (error) {
        console.error("Error while updating the changes.", error);
        alert("Unable to update the changes. Please try again.");
    }

    refreshDraftTableContent(tableBody);
}

// The buttons name their table body in data-draft-table, from draft_table_id in _draftActions.html.
function saveDraftChanges(button) {
    if (!button.dataset.saveUrl) return;

    // Disabled until the table is refreshed, so a double-click can't save twice.
    button.disabled = true;
    postDraftAction(button.dataset.saveUrl, document.getElementById(button.dataset.draftTable));
}

function discardDraftChanges(button) {
    if (!button.dataset.discardUrl) return;

    const shouldDiscard = confirm(`Discard all unsaved ${button.dataset.draftLabel}?`);
    if (!shouldDiscard) return;

    postDraftAction(button.dataset.discardUrl, document.getElementById(button.dataset.draftTable));
}

/*
====================================================================
Interface Filter Draft (Ingoing/Outgoing)
====================================================================
*/

const interfaceFilterDraft = { in: null, out: null };
const interfaceFilterBaseline = { in: null, out: null };
let interfaceFiltersDirty = false;


function markInterfaceFiltersDirty() {
    // Marks the interface filters as dirty, indicating unsaved changes.
    interfaceFiltersDirty = true;
    updateInterfaceActionButtonsState();
}

function updateInterfaceActionButtonsState() {
    // Updates the state of interface action buttons based on whether there are unsaved changes.
    updateDraftActionButtons(interfaceFiltersDirty);
}

function readInterfaceFilterListFromDom(direction) {
    // Reads the list of interface filters from the DOM for the given direction (in/out).
    const container = document.querySelector(
        `.objects-interface-table[data-interface-filter-list="${direction}"]`
    );
    if (!container) return [];

    return Array.from(
        container.querySelectorAll(".objects-interface-table-row[data-filter-id]")
    ).map((rowEl) => ({
        id: rowEl.dataset.filterId,
        name: rowEl.dataset.filterName || "",
        description: rowEl.dataset.filterDescription || "",
        enabled: rowEl.dataset.filterEnabled === "true",
    }));
}

function ensureInterfaceFilterDraft(direction) {
    // Ensures that the interface filter draft for the given direction exists, initializing it from the DOM if necessary.
    if (!interfaceFilterDraft[direction]) {
        const initial = readInterfaceFilterListFromDom(direction);
        interfaceFilterDraft[direction] = initial;
        interfaceFilterBaseline[direction] = initial.map((item) => ({ ...item }));
    }
    return interfaceFilterDraft[direction];
}

function computeInterfaceFilterDiff(direction) {
    // Computes the differences between the current interface filter draft and the baseline for the given direction (in/out).
    const baseline = interfaceFilterBaseline[direction] || [];
    const current = interfaceFilterDraft[direction] || [];
    const currentIds = new Set(current.map((item) => item.id));
    const baselineIndexById = new Map(baseline.map((item, index) => [item.id, index]));


    const removedBeforeId = new Map();
    let pendingRemoved = [];
    baseline.forEach((item, baselineIndex) => {
        if (currentIds.has(item.id)) {
            if (pendingRemoved.length) {
                removedBeforeId.set(item.id, pendingRemoved);
                pendingRemoved = [];
            }
        } else {
            pendingRemoved.push({ ...item, diffStatus: "removed", previousSequence: baselineIndex + 1 });
        }
    });
    const trailingRemoved = pendingRemoved;

    const combined = [];
    current.forEach((item, index) => {
        const anchoredRemovals = removedBeforeId.get(item.id);
        if (anchoredRemovals) combined.push(...anchoredRemovals);

        const baselineIndex = baselineIndexById.get(item.id);
        if (baselineIndex === undefined) {
            combined.push({ ...item, diffStatus: "added", displaySequence: index + 1 });
        } else {
            combined.push({
                ...item,
                diffStatus: "unchanged",
                enabledChanged: item.enabled !== baseline[baselineIndex].enabled,
                previousEnabled: baseline[baselineIndex].enabled,
                sequenceChanged: Boolean(item.moved) && index !== baselineIndex,
                previousSequence: baselineIndex + 1,
                displaySequence: index + 1,
            });
        }
    });
    combined.push(...trailingRemoved);

    return combined;
}

function discardInterfaceFilterChanges(button) {
    if (!interfaceFiltersDirty) return;

    const shouldDiscard = confirm("Discard all unsaved filter changes?");
    if (!shouldDiscard) return;

    ["in", "out"].forEach((direction) => {
        ensureInterfaceFilterDraft(direction);
        interfaceFilterDraft[direction] = (interfaceFilterBaseline[direction] || []).map((item) => ({ ...item }));
    });

    interfaceFiltersDirty = false;

    renderInterfaceFilterRow("in");
    renderInterfaceFilterRow("out");
    updateInterfaceActionButtonsState();
}

function toggleInterfaceFilterEnabled(direction, filterId, button) {
    const draft = ensureInterfaceFilterDraft(direction);
    const entry = draft.find((item) => item.id === filterId);
    if (!entry) return;

    entry.enabled = !entry.enabled;
    markInterfaceFiltersDirty();

    if (showingDifferences) {
        renderInterfaceFilterRow(direction);
        return;
    }

    button.dataset.enabled = entry.enabled ? "true" : "false";
    button.setAttribute("aria-checked", entry.enabled ? "true" : "false");
    button.setAttribute("aria-label", entry.enabled ? "Enabled" : "Disabled");
    button.title = entry.enabled ? "Enabled" : "Disabled";

    const rowEl = button.closest(".objects-interface-table-row");
    if (rowEl) rowEl.dataset.filterEnabled = entry.enabled ? "true" : "false";
}

function toggleSelectorFilterEnabled(button) {
    const isEnabled = button.dataset.enabled === "true";
    const nowEnabled = !isEnabled;
    button.dataset.enabled = nowEnabled ? "true" : "false";
    button.setAttribute("aria-checked", nowEnabled ? "true" : "false");
    button.setAttribute("aria-label", nowEnabled ? "Enabled" : "Disabled");
    button.title = nowEnabled ? "Enabled" : "Disabled";

    const item = button.closest(".membership-list-item");
    if (item) item.dataset.enabled = button.dataset.enabled;
}


function openInterfaceRowFilterEditor(direction, baseUrl) {
    const draft = ensureInterfaceFilterDraft(direction);
    const selectedIds = draft.map((item) => item.id).join(",");

    const separator = baseUrl.includes("?") ? "&" : "?";
    const fullUrl = `${baseUrl}${separator}selected_ids=${encodeURIComponent(selectedIds)}`;

    htmx.ajax("GET", fullUrl, {
        target: "#modal-container",
        swap: "innerHTML",
    }).then(() => reconcileInterfaceSelectorWithDraft(direction));
}

function reconcileInterfaceSelectorWithDraft(direction) {
    const draft = ensureInterfaceFilterDraft(direction);
    const selectedList = document.querySelector("#modal-container .membership-list-selected");
    const availableList = document.querySelector("#modal-container .membership-list-available");
    if (!selectedList || !availableList) return;

    const itemsById = new Map();
    [...selectedList.children, ...availableList.children].forEach((item) => {
        itemsById.set(item.dataset.id, item);
    });

    draft.forEach((entry) => {
        const item = itemsById.get(String(entry.id));
        if (!item) return;

        item.dataset.enabled = entry.enabled ? "true" : "false";
        if (entry.moved) item.dataset.moved = "true";

        const toggle = item.querySelector(".filter-enabled-toggle");
        if (toggle) {
            toggle.dataset.enabled = item.dataset.enabled;
            toggle.setAttribute("aria-checked", item.dataset.enabled);
            toggle.setAttribute("aria-label", entry.enabled ? "Enabled" : "Disabled");
            toggle.title = entry.enabled ? "Enabled" : "Disabled";
        }

        selectedList.appendChild(item);
    });
}

function applyInterfaceRowFilterSelection(selectorType, direction, button) {
    const modal = button.closest(".draggable-modal");
    if (!modal) return;

    const selectedList = modal.querySelector(".membership-list-selected");
    if (!selectedList) return;

    const items = Array.from(selectedList.querySelectorAll(".membership-list-item"));

    interfaceFilterDraft[direction] = items.map((item) => ({
        id: item.dataset.id,
        name: item.dataset.name || "",
        description: item.dataset.description || "",
        enabled: item.dataset.enabled !== "false",
        moved: item.dataset.moved === "true",
    }));

    renderInterfaceFilterRow(direction);
    markInterfaceFiltersDirty();

    const modalContainer = document.getElementById("modal-container");
    if (modalContainer) modalContainer.innerHTML = "";
}

function renderInterfaceFilterRow(direction) {
    ensureInterfaceFilterDraft(direction);
    const currentEntries = interfaceFilterDraft[direction] || [];
    const entries = showingDifferences
        ? computeInterfaceFilterDiff(direction)
        : currentEntries;

    const countCell = document.querySelector(`[data-interface-filter-count="${direction}"]`);
    if (countCell) {
        const textEl = countCell.querySelector(".cell-text") || countCell;
        textEl.textContent = currentEntries.length;
    }

    const listContainer = document.querySelector(
        `.objects-interface-table[data-interface-filter-list="${direction}"]`
    );
    if (!listContainer) return;

    listContainer.querySelectorAll(".objects-interface-table-row").forEach((rowEl) => rowEl.remove());
    const emptyEl = listContainer.querySelector(".objects-interface-empty");

    if (entries.length === 0) {
        if (emptyEl) emptyEl.style.display = "";
        return;
    }
    if (emptyEl) emptyEl.style.display = "none";

    entries.forEach((entry, index) => {
        const rowEl = document.createElement("div");
        rowEl.className = "objects-interface-table-row";
        if (entry.diffStatus === "added") rowEl.classList.add("row-diff-added");
        if (entry.diffStatus === "removed") rowEl.classList.add("row-diff-removed");
        rowEl.dataset.filterId = entry.id;
        rowEl.dataset.filterName = entry.name;
        rowEl.dataset.filterDescription = entry.description;
        rowEl.dataset.filterEnabled = entry.enabled ? "true" : "false";

        rowEl.innerHTML = `
            <div class="objects-interface-table-cell truncate"></div>
            <div class="objects-interface-table-cell truncate"></div>
            <div class="objects-interface-table-cell truncate"></div>
            <div class="objects-interface-table-cell truncate">
                <button type="button" class="btn-reset center-box filter-enabled-toggle" role="switch"
                    aria-checked="${entry.enabled ? "true" : "false"}" data-enabled="${entry.enabled ? "true" : "false"}"
                    aria-label="${entry.enabled ? "Enabled" : "Disabled"}" title="${entry.enabled ? "Enabled" : "Disabled"}">
                    <span class="filter-enabled-toggle-check"></span>
                </button>
            </div>
        `;

        rowEl.children[0].textContent = entry.diffStatus === "removed" ? entry.previousSequence : (entry.displaySequence ?? index + 1);
        rowEl.children[1].textContent = entry.name;
        rowEl.children[2].textContent = entry.description;

        if (entry.sequenceChanged && entry.previousSequence !== entry.displaySequence) {
            rowEl.children[0].textContent = `${entry.previousSequence} → ${entry.displaySequence}`;
            rowEl.children[0].title = `Moved from position ${entry.previousSequence} to ${entry.displaySequence}`;
            // Enable/disable counts as addition/deletion, so its colour takes precedence over the yellow.
            if (!entry.enabledChanged) rowEl.classList.add("row-diff-changed");
        }

        if (entry.enabledChanged) {
            rowEl.classList.add(entry.enabled ? "row-diff-enabled-on" : "row-diff-enabled-off");
            rowEl.children[3].title = `Changed from ${entry.previousEnabled ? "Enabled" : "Disabled"} to ${entry.enabled ? "Enabled" : "Disabled"}`;
        }

        const toggleButton = rowEl.querySelector(".filter-enabled-toggle");
        if (entry.diffStatus === "removed") {
            toggleButton.disabled = true;
        } else {
            toggleButton.addEventListener("click", (event) => {
                event.stopPropagation();
                toggleInterfaceFilterEnabled(direction, entry.id, toggleButton);
            });
        }

        listContainer.appendChild(rowEl);
    });
}

function encodeInterfaceFilterSelection(direction) {
    const draft = ensureInterfaceFilterDraft(direction);
    return draft.map((item) => `${item.id}:${item.enabled ? "true" : "false"}`).join(",");
}

async function saveInterfaceFilterChanges(button) {
    const interfaceId = button.dataset.objectId;
    const saveUrl = button.dataset.saveUrl;
    if (!interfaceId || !saveUrl) return;

    button.disabled = true;

    try {
        const response = await fetch(saveUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "X-CSRFToken": getCsrfToken(),
            },
            body: new URLSearchParams({
                interface_id: interfaceId,
                ingoing_filter_ids: encodeInterfaceFilterSelection("in"),
                outgoing_filter_ids: encodeInterfaceFilterSelection("out"),
            }),
        });

        if (!response.ok) {
            console.error("Failed to save interface filters.", await response.text());
            alert("Unable to save filter changes. Please try again.");
            return;
        }

        interfaceFiltersDirty = false;
        ["in", "out"].forEach((direction) => {
            (interfaceFilterDraft[direction] || []).forEach((item) => { item.moved = false; });
            interfaceFilterBaseline[direction] = (interfaceFilterDraft[direction] || []).map((item) => ({ ...item }));
        });
        updateInterfaceActionButtonsState();
        if (showingDifferences) {
            renderInterfaceFilterRow("in");
            renderInterfaceFilterRow("out");
        }
    } catch (error) {
        console.error("Error while saving interface filters.", error);
        alert("Unable to save filter changes. Please try again.");
    } finally {
        updateInterfaceActionButtonsState();
    }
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


/*
====================================================================
Address Form
====================================================================
*/

function prepareAddressForm(event) {
    const form = event.target;
    const ipv4InputField = form.querySelector('[name="ipv4_input"]');
    const ipv6InputField = form.querySelector('[name="ipv6_input"]');

    const ipv4Input = ipv4InputField?.value.trim() || "";
    const ipv6Input = ipv6InputField?.value.trim() || "";

    if (!ipv4Input && !ipv6Input) {
        event.preventDefault();
        ipv4InputField?.setCustomValidity("Please enter at least one IPv4 or IPv6 value.");
        ipv4InputField?.reportValidity();
    }

    ipv4InputField?.setCustomValidity("");
    ipv6InputField?.setCustomValidity("");


}


/*
====================================================================
Membership Selectors
====================================================================
*/

function initializeMembershipSelectors(root = document) {
    root.querySelectorAll(".membership-selector").forEach((selector) => {
        if (selector.dataset.membershipInitialized === "true") {
            return;
        }
        selector.dataset.membershipInitialized = "true";

        const inputName = selector.dataset.inputName;
        const isFilterSelector = selector.dataset.selectorType === "ingoing_filter"
            || selector.dataset.selectorType === "outgoing_filter";
        const availableList = selector.querySelector(".membership-list-available");
        const selectedList = selector.querySelector(".membership-list-selected");

        let draggedItem = null;
        // Where the dragged item started, to tell whether the live preview moved it.
        let dragOrigin = null;
        let dropCompleted = false;

        selector.querySelectorAll(".membership-list-item").forEach(setupDraggableItem);

        // Items inserted by htmx later (e.g. an address created from the submodal) get the same listeners.
        selector.addEventListener("htmx:load", (event) => {
            if (event.target.matches(".membership-list-item")) {
                setupDraggableItem(event.target);
            }
        });

        // A created item arrives already highlighted, so the previous highlight is cleared first.
        selector.addEventListener("htmx:beforeSwap", () => clearRecentlyDropped());

        // The last moved filter stays highlighted until another filter is selected.
        function clearRecentlyDropped() {
            selector.querySelectorAll(".membership-list-item.recently-dropped")
                .forEach((el) => el.classList.remove("recently-dropped"));
        }

        function setupDraggableItem(item) {
            item.addEventListener("mousedown", clearRecentlyDropped);
            // Keep fixed rows in place; don't give them drag or double-click handlers.
            if (item.classList.contains("membership-list-fixed")) {
                return;
            }

            item.addEventListener("dragstart", () => {
                draggedItem = item;
                dragOrigin = { list: item.parentElement, nextSibling: item.nextElementSibling };
                dropCompleted = false;
                item.classList.add("dragging");
            });

            item.addEventListener("dragend", () => {
                // Released outside a list: keep the item where the preview last placed it.
                const movedByPreview = dragOrigin
                    && (item.parentElement !== dragOrigin.list || item.nextElementSibling !== dragOrigin.nextSibling);
                if (!dropCompleted && movedByPreview) {
                    finalizeItem(item.parentElement);
                }
                item.classList.remove("dragging");
                draggedItem = null;
                dragOrigin = null;
            });

            item.addEventListener("dblclick", () => {
                const currentList = item.parentElement;
                draggedItem = item;

                if (currentList === availableList) {
                    moveItem(selectedList);
                } else {
                    moveItem(availableList);
                }

                draggedItem = null;
            });
        }

        function ensureHiddenInput(item, shouldExist) {
            let hiddenInput = item.querySelector(`input[type="hidden"][name="${inputName}"]`);

            if (shouldExist && !hiddenInput) {
                hiddenInput = document.createElement("input");
                hiddenInput.type = "hidden";
                hiddenInput.name = inputName;
                hiddenInput.value = item.dataset.id;
                item.appendChild(hiddenInput);
            }

            if (!shouldExist && hiddenInput) {
                hiddenInput.remove();
            }
        }

        function ensureFilterEnabledToggle(item) {
            if (item.querySelector(".filter-enabled-toggle")) return;

            if (item.dataset.enabled === undefined) {
                item.dataset.enabled = "true";
            }

            const enabled = item.dataset.enabled !== "false";
            const button = document.createElement("button");
            button.type = "button";
            button.className = "btn-reset center-box filter-enabled-toggle";
            button.setAttribute("role", "switch");
            button.dataset.enabled = enabled ? "true" : "false";
            button.setAttribute("aria-checked", enabled ? "true" : "false");
            button.setAttribute("aria-label", enabled ? "Enabled" : "Disabled");
            button.title = enabled ? "Enabled" : "Disabled";
            button.addEventListener("click", (event) => {
                event.stopPropagation();
                toggleSelectorFilterEnabled(button);
            });

            const check = document.createElement("span");
            check.className = "filter-enabled-toggle-check";
            button.appendChild(check);

            item.appendChild(button);
        }

        function removeFilterEnabledToggle(item) {
            item.querySelector(".filter-enabled-toggle")?.remove();
        }

        function getDropTarget(list, y) {
            const items = [
                ...list.querySelectorAll(
                    ".membership-list-item:not(.dragging):not(.membership-list-fixed)"
                )
            ];

            return items.find((item) => {
                const rect = item.getBoundingClientRect();
                return y < rect.top + rect.height / 2;
            }) || null;
        }

        function existsInList(targetList) {
            return Array.from(targetList.querySelectorAll(".membership-list-item"))
                .some(item => item !== draggedItem && item.dataset.id === draggedItem.dataset.id);
        }

        // Moves the dragged item to where it would land, so the user sees the drop position while dragging.
        function previewItem(targetList, y) {
            if (!draggedItem || existsInList(targetList)) return;

            const dropTarget = getDropTarget(targetList, y);
            const alreadyInPlace = draggedItem.parentElement === targetList
                && (dropTarget
                    ? draggedItem.nextElementSibling === dropTarget
                    : !draggedItem.nextElementSibling);

            if (alreadyInPlace) return;

            targetList.insertBefore(draggedItem, dropTarget);
        }

        function moveItem(targetList, y = null) {
            if (!draggedItem) return;

            if (existsInList(targetList)) return;

            const dropTarget = y !== null ? getDropTarget(targetList, y) : null;

            if (dropTarget) {
                targetList.insertBefore(draggedItem, dropTarget);
            } else {
                targetList.appendChild(draggedItem);
            }

            finalizeItem(targetList);
        }

        // Applies list-specific state to the dragged item once it has its final position.
        function finalizeItem(targetList) {
            ensureHiddenInput(draggedItem, targetList === selectedList);

            if (isFilterSelector) {
                if (targetList === selectedList) {
                    ensureFilterEnabledToggle(draggedItem);
                    // Only the filter the user placed is marked; filters that shift because of it are not.
                    draggedItem.dataset.moved = "true";
                } else {
                    removeFilterEnabledToggle(draggedItem);
                    delete draggedItem.dataset.moved;
                }
            }

            clearRecentlyDropped();
            draggedItem.classList.add("recently-dropped");
        }

        [availableList, selectedList].forEach((list) => {
            list.addEventListener("dragover", (event) => {
                event.preventDefault();
                previewItem(list, event.clientY);
            });

            list.addEventListener("drop", (event) => {
                event.preventDefault();
                dropCompleted = true;

                // Released at its original spot: nothing to mark or highlight.
                const atOrigin = dragOrigin
                    && draggedItem?.parentElement === dragOrigin.list
                    && draggedItem.nextElementSibling === dragOrigin.nextSibling;
                if (atOrigin) return;

                moveItem(list, event.clientY);
            });
        });
    });
}


/*
====================================================================
User Menu
====================================================================
*/

function toggleUserMenu(event) {
    event.stopPropagation();

    const dropdown = document.getElementById("user-menu-dropdown");
    if (!dropdown) return;

    dropdown.classList.toggle("hidden");
}

function closeUserMenuOnOutsideClick(event) {
    const menu = document.querySelector(".user-menu");
    if (!menu) return;

    const dropdown = document.getElementById("user-menu-dropdown");
    if (!dropdown) return;

    if (!menu.contains(event.target)) {
        dropdown.classList.add("hidden");
    }
}


/*
====================================================================
Expandable Rows
====================================================================
*/

function expandRow(rowId) {
    const detailsRow = document.getElementById(`details-${rowId}`);
    const openedRow = document.getElementById(`row-${rowId}`);

    if (!detailsRow || !openedRow) return;

    if (detailsRow.style.display === "table-row") {
        detailsRow.style.display = "none";
        openedRow.classList.remove("expanded-row");
    } else {
        detailsRow.style.display = "table-row";
        openedRow.classList.add("expanded-row");
    }
}

// Rows that also navigate on double-click wait before expanding,
// so a double-click doesn't open and close the row before redirecting.
const ROW_DBLCLICK_DELAY_MS = 180;
const pendingRowExpands = {};

function expandRowDelayed(event, rowId) {
    if (event.detail > 1) return;

    clearTimeout(pendingRowExpands[rowId]);
    pendingRowExpands[rowId] = setTimeout(() => {
        delete pendingRowExpands[rowId];
        expandRow(rowId);
    }, ROW_DBLCLICK_DELAY_MS);
}

function navigateFromRow(event, rowId, url) {
    if (event.target.closest("button, a")) return;

    clearTimeout(pendingRowExpands[rowId]);
    delete pendingRowExpands[rowId];
    window.location.href = url;
}

function focusAndExpandFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const rowId = params.get("expand_id");
    if (!rowId) return;

    let attempts = 0;
    const maxAttempts = 30;

    const interval = setInterval(function () {
        const row = document.getElementById(`row-${rowId}`);
        const detailsRow = document.getElementById(`details-${rowId}`);

        if (row && detailsRow) {
            if (window.getComputedStyle(detailsRow).display !== "table-row") {
                expandRow(rowId);
            }

            setTimeout(function () {
                row.scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });
            }, 200);

            clearInterval(interval);
            window.history.replaceState({}, "", window.location.pathname);
        }

        attempts++;
        if (attempts >= maxAttempts) {
            clearInterval(interval);
        }
    }, 200);
}

function focusAndExpandRow(rowId) {
    const row = document.getElementById(`row-${rowId}`);
    const detailsRow = document.getElementById(`details-${rowId}`);

    if (!row || !detailsRow) return;

    if (window.getComputedStyle(detailsRow).display !== "table-row") {
        expandRow(rowId);
    }

    row.scrollIntoView({
        behavior: "smooth",
        block: "center",
    });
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

    if (interfaceFiltersDirty) {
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
Rule Reordering
====================================================================
*/

function getCsrfToken() {
    const cookieValue = document.cookie
        .split(";")
        .map((cookie) => cookie.trim())
        .find((cookie) => cookie.startsWith("csrftoken="));

    if (!cookieValue) return "";

    return decodeURIComponent(cookieValue.split("=")[1]);
}

function getDetailsRowForMainRow(mainRow) {
    if (!mainRow?.id) return null;
    return document.getElementById(mainRow.id.replace("row-", "details-"));
}

function moveRuleRowPair(draggedMainRow, targetMainRow, placeBefore) {
    if (!draggedMainRow || !targetMainRow || draggedMainRow === targetMainRow) return;

    const draggedDetailsRow = getDetailsRowForMainRow(draggedMainRow);
    const targetDetailsRow = getDetailsRowForMainRow(targetMainRow);

    if (placeBefore) {
        targetMainRow.parentNode.insertBefore(draggedMainRow, targetMainRow);
        if (draggedDetailsRow) {
            targetMainRow.parentNode.insertBefore(draggedDetailsRow, targetMainRow);
        }
    } else {
        const insertionAnchor = targetDetailsRow?.nextSibling || targetMainRow.nextSibling;
        targetMainRow.parentNode.insertBefore(draggedMainRow, insertionAnchor);
        if (draggedDetailsRow) {
            targetMainRow.parentNode.insertBefore(draggedDetailsRow, insertionAnchor);
        }
    }
}

// The last moved rule stays highlighted until another rule is selected.
// Stored by row id because the table is re-rendered after each reorder.
let recentlyDroppedRuleRowId = null;

// Runs on htmx:afterSettle, since settling resets the class of rows that keep their id.
function restoreRecentlyDroppedRuleRow() {
    if (!recentlyDroppedRuleRowId) return;
    document.getElementById(recentlyDroppedRuleRowId)?.classList.add("recently-dropped");
}

function initializeRuleRowDragAndDrop(root = document) {
    const rulesBody = root.querySelector("#rules-table");

    if (!rulesBody || rulesBody.dataset.dragInitialized === "true") {
        return;
    }

    const reorderUrl = rulesBody.dataset.reorderUrl;

    if (!reorderUrl) {
        return;
    }

    rulesBody.dataset.dragInitialized = "true";

    let draggedMainRow = null;
    // Where the dragged row started, to tell whether the live preview moved it.
    let dragOriginPreviousSibling = null;
    let dropCompleted = false;

    // Only include actual draggable rule rows.
    // Do not include any expanded/detail/child rows in the sequence calculation.
    const getMainRows = () => {
        return Array.from(
            rulesBody.querySelectorAll(
                "tr[data-rules-draggable='true']"
            )
        );
    };

    const clearRecentlyDropped = () => {
        recentlyDroppedRuleRowId = null;
        rulesBody.querySelectorAll("tr.recently-dropped")
            .forEach((row) => row.classList.remove("recently-dropped"));
    };

    getMainRows().forEach((row) => {
        row.addEventListener("mousedown", clearRecentlyDropped);

        row.addEventListener("dragstart", (event) => {
            draggedMainRow = row;
            // Previous sibling, since the next one is the row's own details row that moves with it.
            dragOriginPreviousSibling = row.previousElementSibling;
            dropCompleted = false;
            row.classList.add("dragging");

            // Collapse an expanded row so only the compact row is dragged around.
            const detailsRow = getDetailsRowForMainRow(row);
            if (detailsRow && detailsRow.style.display === "table-row") {
                detailsRow.style.display = "none";
                row.classList.remove("expanded-row");
            }

            if (event.dataTransfer) {
                event.dataTransfer.effectAllowed = "move";
                event.dataTransfer.setData("text/plain", row.id);
            }
        });

        row.addEventListener("dragend", () => {
            // Released outside the table: keep the row where the preview last placed it.
            const movedByPreview = row.previousElementSibling !== dragOriginPreviousSibling;
            if (!dropCompleted && movedByPreview) {
                saveRuleOrder(row);
            }
            row.classList.remove("dragging");
            draggedMainRow = null;
            dragOriginPreviousSibling = null;
        });
    });

    rulesBody.addEventListener("dragover", (event) => {
        if (!draggedMainRow) {
            return;
        }

        event.preventDefault();

        const targetMainRow = event.target.closest(
            "tr[data-rules-draggable='true']"
        );

        if (!targetMainRow || targetMainRow === draggedMainRow) {
            return;
        }

        const rect = targetMainRow.getBoundingClientRect();
        const placeBefore = event.clientY < rect.top + rect.height / 2;

        moveRuleRowPair(draggedMainRow, targetMainRow, placeBefore);
    });

    rulesBody.addEventListener("drop", (event) => {
        if (!draggedMainRow) {
            return;
        }

        event.preventDefault();
        dropCompleted = true;

        // Released at its original spot: nothing to save or highlight.
        if (draggedMainRow.previousElementSibling === dragOriginPreviousSibling) {
            return;
        }

        saveRuleOrder(draggedMainRow);
    });

    // Stages the new order in the user's draft. The server needs every rule in the list, including rows that
    // can't be dragged, but not rules deleted in the draft.
    async function saveRuleOrder(movedRow) {
        const movedKey = movedRow.dataset.ruleKey;

        if (!movedKey) {
            return;
        }

        // Get the rows after moveRuleRowPair() has updated the DOM.
        const order = Array.from(
            rulesBody.querySelectorAll("tr.main-row[data-rule-key]:not(.row-diff-removed)")
        ).map((row) => row.dataset.ruleKey);

        clearRecentlyDropped();
        recentlyDroppedRuleRowId = movedRow.id;
        movedRow.classList.add("recently-dropped");

        const csrfToken = getCsrfToken();

        try {
            const response = await fetch(reorderUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                    "X-CSRFToken": csrfToken,
                },
                body: new URLSearchParams({
                    order: order.join(","),
                    moved_key: movedKey,
                }),
            });

            if (!response.ok) {
                console.error("Failed to reorder rules.", await response.text());
                refreshDraftTableContent(rulesBody);
                return;
            }

            refreshDraftTableContent(rulesBody);
        } catch (error) {
            console.error("Error while reordering rules.", error);
            refreshDraftTableContent(rulesBody);
        }
    }
}


/*
====================================================================
Rule Draft (Enabled on the rules page)
====================================================================
Save and Discard use saveDraftChanges and discardDraftChanges in Draft Actions.
*/

function toggleRuleEnabled(button) {
    if (!button.dataset.toggleUrl) return;

    // Disabled until the table is refreshed, so a double-click can't send two toggles that overwrite each other.
    button.disabled = true;
    postDraftAction(button.dataset.toggleUrl, document.getElementById("rules-table"));
}


/*
====================================================================
Tag List Overflow
====================================================================
*/

function initTagOverflow(root = document) {
    root.querySelectorAll(".tag-list-container").forEach((container) => {
        const previousIndicator = container.querySelector(".tag-overflow-indicator");
        previousIndicator?.remove();

        const items = Array.from(container.querySelectorAll(".tag-item"));
        items.forEach((item) => {
            item.style.display = "";
        });

        if (items.length === 0 || container.scrollWidth <= container.clientWidth) {
            return;
        }

        const containerWidth = container.clientWidth;
        const indicator = document.createElement("span");
        indicator.className = "cell-text truncate tag-item tag-pill tag-pill--muted tag-overflow-indicator";
        const indicatorWidth = measureIndicatorWidth(container, indicator);

        let usedWidth = 0;
        let firstHiddenIndex = items.length;
        for (let i = 0; i < items.length; i += 1) {
            usedWidth += outerWidth(items[i]);
            if (usedWidth > containerWidth - indicatorWidth) {
                firstHiddenIndex = i;
                break;
            }
        }

        const hiddenItems = items.slice(firstHiddenIndex);
        if (hiddenItems.length === 0) {
            return;
        }

        hiddenItems.forEach((item) => {
            item.style.display = "none";
        });

        indicator.textContent = `+${hiddenItems.length}`;
        indicator.title = hiddenItems.map((item) => item.title || item.textContent.trim()).join(", ");
        container.appendChild(indicator);
    });
}

function outerWidth(element) {
    const marginRight = parseFloat(getComputedStyle(element).marginRight) || 0;
    return element.offsetWidth + marginRight;
}

function measureIndicatorWidth(container, indicator) {
    indicator.textContent = "+99";
    indicator.style.visibility = "hidden";
    indicator.style.position = "absolute";
    container.appendChild(indicator);
    const width = outerWidth(indicator);
    indicator.remove();
    indicator.style.visibility = "";
    indicator.style.position = "";
    return width;
}


/*
====================================================================
Event Listeners
====================================================================
*/

document.addEventListener("click", handleToggleButtonClick);
document.addEventListener("click", closeUserMenuOnOutsideClick);
document.addEventListener("mousemove", handleModalMouseMove);
document.addEventListener("mouseup", handleModalMouseUp);
document.addEventListener("click", handleBackdropClickSuppression, true);

document.addEventListener("DOMContentLoaded", function () {
    initDraggableModals();
    initializeMembershipSelectors(document);
    initializeRuleRowDragAndDrop(document);
    focusAndExpandFromUrl();
    initTagOverflow(document);
});

document.addEventListener("htmx:afterSwap", function (event) {
    initDraggableModals();
    initializeMembershipSelectors(event.target);
    initializeRuleRowDragAndDrop(event.target);
    focusAndExpandFromUrl();
    initTagOverflow(event.target);
});

document.addEventListener("htmx:afterSettle", focusAndExpandFromUrl);
document.addEventListener("htmx:afterSettle", restoreRecentlyDroppedRuleRow);
// Refreshed tables and buttons are rendered with differences shown, so the user's choice is applied again.
document.addEventListener("htmx:afterSettle", applyDifferencesVisibility);
document.addEventListener("click", handleGenerateConfigButtonClick);

document.addEventListener("click", function (event) {
    if (!interfaceFiltersDirty) return;

    const link = event.target.closest("a[href]");
    if (!link || link.target === "_blank") return;
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

    const proceed = confirm("You have unsaved filter changes that haven't been saved. Leave this page anyway?");
    if (!proceed) {
        event.preventDefault();
        return;
    }

    // Confirmed via the custom dialog above; suppress the native beforeunload prompt for this navigation.
    interfaceFiltersDirty = false;
});

window.addEventListener("beforeunload", function (event) {
    if (!interfaceFiltersDirty) return;

    event.preventDefault();
});

let tagOverflowResizeTimeout = null;
window.addEventListener("resize", function () {
    clearTimeout(tagOverflowResizeTimeout);
    tagOverflowResizeTimeout = setTimeout(() => initTagOverflow(document), 150);
});

/*
====================================================================
Tag search within a modal
====================================================================
*/

function getModalTagParts(element) {
    const form = element.closest("form.modal-form");
    if (!form) return null;

    const searchContainer = form.querySelector(".modal-search-container");

    return {
        form,
        searchContainer,
        searchInput: searchContainer?.querySelector(".search-input-modal"),
        dropdown: searchContainer?.querySelector(".search-dropdown-modal"),
        tagList: form.querySelector(".modal-tag-list"),
        tagInputs: form.querySelector(".modal-tag-inputs"),
    };
}

function filterModalTagSearch(input) {
    const parts = getModalTagParts(input);
    if (!parts?.dropdown || !parts.tagInputs) return;

    const filter = input.value.trim().toUpperCase();
    const selectedTagIds = new Set(
        Array.from(parts.tagInputs.querySelectorAll('input[name="tag_ids"]')).map((tagInput) => tagInput.value)
    );

    let hasMatches = false;

    parts.dropdown.querySelectorAll(".search-result").forEach((result) => {
        const searchText = (result.dataset.search || result.textContent || "").toUpperCase();
        const matches = filter.length > 0 && !selectedTagIds.has(result.dataset.tagId) && searchText.includes(filter);

        result.style.display = matches ? "" : "none";
        if (matches) hasMatches = true;
    });

    parts.dropdown.style.display = hasMatches ? "block" : "none";
}

function addTagToModal(result) {
    const parts = getModalTagParts(result);
    if (!parts?.tagList || !parts.tagInputs) return;

    const tagId = result.dataset.tagId;
    if (parts.tagInputs.querySelector(`input[name="tag_ids"][value="${CSS.escape(tagId)}"]`)) return;

    parts.tagList.querySelector(".no-tags-message")?.remove();

    const tag = document.createElement("span");
    tag.className = "tag-pill modal-tag-item";
    tag.dataset.tagId = tagId;
    if (result.dataset.tagColor) {
        tag.style.setProperty("--tag-color", result.dataset.tagColor);
    }

    const removeButton = document.createElement("button");
    removeButton.type = "button";
    removeButton.className = "btn-reset center-box modal-tag-remove";
    removeButton.setAttribute("aria-label", "Remove tag");

    const icon = document.createElement("img");
    icon.className = "btn-icon cancel-icon";
    icon.src = parts.searchContainer.dataset.cancelIcon;
    icon.alt = "";
    icon.setAttribute("aria-hidden", "true");

    removeButton.appendChild(icon);
    tag.append(document.createTextNode(result.dataset.tagName || ""), removeButton);
    parts.tagList.appendChild(tag);

    const hiddenInput = document.createElement("input");
    hiddenInput.type = "hidden";
    hiddenInput.name = "tag_ids";
    hiddenInput.value = tagId;
    parts.tagInputs.appendChild(hiddenInput);

    if (parts.searchInput) parts.searchInput.value = "";
    if (parts.dropdown) parts.dropdown.style.display = "none";
}

function removeTagFromModal(button) {
    const parts = getModalTagParts(button);
    const tag = button.closest(".modal-tag-item");
    const tagId = tag?.dataset.tagId;
    if (!parts?.tagList || !parts.tagInputs || !tagId) return;

    tag.remove();
    parts.tagInputs.querySelector(`input[name="tag_ids"][value="${CSS.escape(tagId)}"]`)?.remove();

    if (!parts.tagList.querySelector(".modal-tag-item")) {
        const emptyMessage = document.createElement("p");
        emptyMessage.className = "no-tags-message";
        emptyMessage.textContent = "No tags added.";
        parts.tagList.appendChild(emptyMessage);
    }
}

document.addEventListener("input", function (event) {
    if (event.target.matches(".modal-search-container .search-input-modal")) {
        filterModalTagSearch(event.target);
    }
});

document.addEventListener("click", function (event) {
    const searchInput = event.target.closest(".modal-search-container .search-input-modal");
    if (searchInput) {
        filterModalTagSearch(searchInput);
    }

    const result = event.target.closest(".modal-search-container .search-result");
    if (result) {
        addTagToModal(result);
    }

    const removeButton = event.target.closest(".modal-tag-remove");
    if (removeButton) {
        removeTagFromModal(removeButton);
    }

    document.querySelectorAll(".modal-search-container").forEach((container) => {
        if (!container.contains(event.target)) {
            const dropdown = container.querySelector(".search-dropdown-modal");
            if (dropdown) dropdown.style.display = "none";
        }
    });
}, true);
