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
