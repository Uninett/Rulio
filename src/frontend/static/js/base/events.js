/*
====================================================================
Event Listeners
====================================================================
Listeners shared by all pages. Page-specific listeners are in their own file in pages/.
*/

document.addEventListener("click", handleToggleButtonClick);
document.addEventListener("click", closeUserMenuOnOutsideClick);
document.addEventListener("mousemove", handleModalMouseMove);
document.addEventListener("mouseup", handleModalMouseUp);
document.addEventListener("click", handleBackdropClickSuppression, true);

document.addEventListener("DOMContentLoaded", function () {
    initDraggableModals();
    initializeMembershipSelectors(document);
    focusAndExpandFromUrl();
    initTagOverflow(document);
});

document.addEventListener("htmx:afterSwap", function (event) {
    initDraggableModals();
    initializeMembershipSelectors(event.target);
    focusAndExpandFromUrl();
    initTagOverflow(event.target);
});

document.addEventListener("htmx:afterSettle", focusAndExpandFromUrl);
// Refreshed tables and buttons are rendered with differences shown, so the user's choice is applied again.
document.addEventListener("htmx:afterSettle", applyDifferencesVisibility);

let tagOverflowResizeTimeout = null;
window.addEventListener("resize", function () {
    clearTimeout(tagOverflowResizeTimeout);
    tagOverflowResizeTimeout = setTimeout(() => initTagOverflow(document), 150);
});
