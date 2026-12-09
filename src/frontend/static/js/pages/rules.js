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

/*
====================================================================
Event Listeners
====================================================================
*/

document.addEventListener("DOMContentLoaded", function () {
    initializeRuleRowDragAndDrop(document);
});

document.addEventListener("htmx:afterSwap", function (event) {
    initializeRuleRowDragAndDrop(event.target);
});

document.addEventListener("htmx:afterSettle", restoreRecentlyDroppedRuleRow);
