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
