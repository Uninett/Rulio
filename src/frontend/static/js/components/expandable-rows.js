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
