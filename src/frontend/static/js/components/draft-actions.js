/*
====================================================================
Draft Actions (Hide Differences / Discard / Save)
====================================================================
Shared by the pages that include partials/_draftActions.html.
*/

// Whether unsaved changes are highlighted. Kept across table refreshes, so the choice stays after each edit.
let showingDifferences = true;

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
}

// Reloads the page content around a table body from its data-content-url, keeping the scroll position and
// expanded rows (the interface page shows its filter lists in expanded rows).
function refreshDraftTableContent(tableBody) {
    if (!tableBody) {
        console.warn("Draft table body not found, check the button's data-draft-table.");
        return;
    }

    const contentUrl = tableBody.dataset.contentUrl;
    if (!contentUrl) return;

    // The page's content root, e.g. #rules-content, #filters-content or #devices-content.
    const contentRoot = tableBody.closest("[id$='-content']");
    if (!contentRoot) return;

    refreshContent(contentUrl, `#${contentRoot.id}`);
}

// Pages whose draft is kept on the server post each action, then refresh the table to show the new draft.
// body is optional form data, e.g. the interface filter editor's selection. Returns whether the action succeeded.
async function postDraftAction(url, tableBody, body = null) {
    let succeeded = false;

    try {
        const response = await fetch(url, {
            method: "POST",
            headers: { "X-CSRFToken": getCsrfToken() },
            body,
        });
        succeeded = response.ok;

        if (!response.ok) {
            alert(await response.text());
        }
    } catch (error) {
        console.error("Error while updating the changes.", error);
        alert("Unable to update the changes. Please try again.");
    }

    refreshDraftTableContent(tableBody);
    return succeeded;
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
