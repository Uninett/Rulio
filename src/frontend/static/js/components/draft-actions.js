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
