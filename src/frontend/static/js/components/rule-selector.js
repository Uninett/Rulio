/*
====================================================================
Rule Selector
====================================================================
*/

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
