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
