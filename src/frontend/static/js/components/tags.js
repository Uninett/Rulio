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
