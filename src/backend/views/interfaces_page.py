from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from backend.objects.filters.filter import Filter
from backend.services.draft import DraftError, changes_pending
from backend.services.helper_user_tenant import can_write_tenant
from backend.services.interface_filter_draft import (
    INTERFACE_DIRECTION_LABELS,
    apply_interface_filter_draft,
    build_interface_filter_changeset,
    discard_interface_filter_drafts,
    load_interface_filter_state,
    stage_interface_filter_enable_toggle,
    stage_interface_filter_selection,
)
from backend.utils.logger import set_up_logger
from backend.views.search import get_global_search_results
from backend.views.session import get_tenant_context
from constants import GLOBAL_TENANT_ID

logger = set_up_logger(__name__)

SELECTOR_TYPE_BY_DIRECTION = {"in": "ingoing_filter", "out": "outgoing_filter"}
DIRECTION_BY_SELECTOR_TYPE = {
    selector_type: direction for direction, selector_type in SELECTOR_TYPE_BY_DIRECTION.items()
}


"""
====================================================================
Interface Page
====================================================================
"""


# One filter row in a direction's list, with the same diff colours as the rules table. A moved row is yellow,
# unless its enable toggle also changed, since that colour (green or red) takes precedence.
def _interface_filter_row(entry: dict, interface_id: int, direction: str) -> dict:
    enabled = entry["fields"]["enable"]
    is_removed = entry["status"] == "removed"

    if entry["status"] == "added":
        diff_classes = "row-diff-added"
    elif is_removed:
        diff_classes = "row-diff-removed"
    elif entry["enable_changed"]:
        diff_classes = "row-diff-enabled-on" if enabled else "row-diff-enabled-off"
    elif entry["moved"]:
        diff_classes = "row-diff-changed"
    else:
        diff_classes = ""

    enable_was = None
    if entry["enable_changed"]:
        previous = "Enabled" if entry["previous_fields"]["enable"] else "Disabled"
        enable_was = f"Changed from {previous} to {'Enabled' if enabled else 'Disabled'}"

    return {
        "key": entry["key"],
        "id": entry["filter_id"],
        "name": entry["name"],
        "description": entry["description"],
        "enabled": enabled,
        "sequence": entry["sequence"],
        "previous_sequence": entry["previous_sequence"],
        "moved": entry["moved"],
        "is_removed": is_removed,
        "diff_classes": diff_classes,
        "enable_was": enable_was,
        "toggle_url": reverse(
            "toggle-interface-filter-enable-view",
            kwargs={"interface_id": interface_id, "direction": direction, "row_key": entry["key"]},
        ),
    }


@login_required(login_url="login")
def interface_view(request, interface_id):
    tenant_id = request.session.get("current_tenant_id")

    if not tenant_id:
        context = {
            "active_page": "interfaces",
            "title": "Interfaces",
            "page_title": "Interfaces",
            "object_type": "interfaces",
            "device": None,
            "interface": None,
            "filters": {"headers": ["Direction", "Filters", ""], "rows": [], "has_changes": False},
            **get_tenant_context(request),
        }

        if request.headers.get("HX-Request") == "true":
            return render(request, "partials/_page_content.html", context)

        return render(request, "interface_filters.html", context)

    tenant_id = int(tenant_id)
    headers = ["Direction", "Filters", ""]
    rows = []
    has_changes = False

    # The rows show the saved filter links with this user's unsaved changes applied.
    for direction, direction_label in INTERFACE_DIRECTION_LABELS.items():
        try:
            interface, baseline, _baseline_by_key, changes = load_interface_filter_state(
                request.user, tenant_id, interface_id, direction
            )
        except DraftError:
            raise Http404(f"Interface with ID {interface_id} does not exist.")

        device = interface.device
        has_changes = has_changes or changes_pending(changes)
        filter_rows = [
            _interface_filter_row(entry, interface.id, direction)
            for entry in build_interface_filter_changeset(baseline, changes)
        ]
        selector_url = reverse(
            "interface-selector-modal", kwargs={"selector_type": SELECTOR_TYPE_BY_DIRECTION[direction]}
        )

        rows.append(
            {
                "id": f"interface-{interface.id}-{direction}",
                "direction": direction,
                "edit_url": f"{selector_url}?interface_id={interface.id}",
                "is_global": device.tenant_id == GLOBAL_TENANT_ID,
                "can_write": can_write_tenant(request.user, device.tenant_id),
                # The count is the filters there will be after saving.
                "cells": [
                    direction_label,
                    sum(1 for row in filter_rows if not row["is_removed"]),
                ],
                "expand": [
                    {
                        "label": "Filters",
                        "headers": [
                            "",
                            "Filter Name",
                            "Description",
                            "Enabled",
                        ],
                        "value": filter_rows,
                        "modal_on_dblclick": True,
                    },
                ],
            }
        )

    breadcrumbs = [
        {"label": "Devices", "url": reverse("devices")},
        {"label": device.name, "url": f"{reverse('devices')}?expand_id=device-{device.id}"},
        {"label": interface.name, "url": None},
    ]
    context = {
        "active_page": "interfaces",
        "title": interface.name,
        "page_title": interface.name,
        "breadcrumbs": breadcrumbs,
        "object_type": "interfaces",
        "device": device,
        "interface": interface,
        "current_device_id": device.id,
        "current_interface_id": interface.id,
        "search_results": get_global_search_results(request),
        "filters": {
            "headers": headers,
            "rows": rows,
            "has_changes": has_changes,
        },
        **get_tenant_context(request),
    }

    if request.headers.get("HX-Request") == "true":
        return render(request, "partials/_page_content.html", context)

    return render(request, "interface_filters.html", context)


"""
====================================================================
Interface Filter Draft Actions
====================================================================
"""


# Reads the editor's selection: "id:enabled" tokens in policy order, e.g. "3:true,7:false".
def _parse_filter_selection(raw: str) -> list[tuple[int, bool]]:
    selection = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        filter_id, _separator, enabled = token.partition(":")
        try:
            selection.append((int(filter_id), enabled.strip().lower() != "false"))
        except ValueError:
            raise DraftError("Invalid filter selection.")
    return selection


def _parse_filter_ids(raw: str) -> list[int]:
    try:
        return [int(value) for value in raw.split(",") if value.strip()]
    except ValueError:
        raise DraftError("Invalid filter selection.")


# Runs a draft action in the current tenant. Errors are returned as text, which postDraftAction shows the user.
def _interface_draft_response(request, error_prefix: str, action) -> HttpResponse:
    if request.method != "POST":
        return HttpResponse("Method not allowed.", status=405)

    tenant_id_raw = request.session.get("current_tenant_id")
    if not tenant_id_raw:
        return HttpResponse("No tenant selected.", status=400)

    try:
        action(int(tenant_id_raw))
    except PermissionDenied as exc:
        return HttpResponse(f"{error_prefix}: {exc}", status=403)
    except ValueError as exc:
        return HttpResponse(f"{error_prefix}: {exc}", status=400)

    return HttpResponse(status=204)


# Replaces one direction's filter list in the user's draft with the selection from the filter editor.
@login_required(login_url="login")
def stage_interface_filters_view(request, interface_id, direction):
    def action(tenant_id):
        stage_interface_filter_selection(
            actor=request.user,
            tenant_id=tenant_id,
            interface_id=interface_id,
            direction=direction,
            selection=_parse_filter_selection(request.POST.get("filters", "")),
            moved_ids=_parse_filter_ids(request.POST.get("moved", "")),
        )

    return _interface_draft_response(request, "Could not update filters", action)


# row_key is "filter-<id>".
@login_required(login_url="login")
def toggle_interface_filter_enable_view(request, interface_id, direction, row_key):
    def action(tenant_id):
        stage_interface_filter_enable_toggle(
            actor=request.user, tenant_id=tenant_id, interface_id=interface_id, direction=direction, key=row_key
        )

    return _interface_draft_response(request, "Could not change filter", action)


# Writes the user's drafts for both directions of the interface. On any error nothing is saved and the drafts are kept.
@login_required(login_url="login")
def save_interface_filter_draft_view(request, interface_id):
    def action(tenant_id):
        apply_interface_filter_draft(actor=request.user, tenant_id=tenant_id, interface_id=interface_id)

    return _interface_draft_response(request, "Could not save filter changes", action)


# Throws away the user's drafts for both directions of the interface.
@login_required(login_url="login")
def discard_interface_filter_draft_view(request, interface_id):
    def action(tenant_id):
        discard_interface_filter_drafts(request.user, tenant_id, interface_id)

    return _interface_draft_response(request, "Could not discard filter changes", action)


"""
====================================================================
Filter Editor Modal
====================================================================
"""


# The editor for one direction of an interface. The selected list is the user's draft (order, enabled and the
# filters they dragged), so reopening the editor shows the unsaved changes.
@login_required(login_url="login")
def get_interface_filter_selector_modal(request, selector_type: str):
    direction = DIRECTION_BY_SELECTOR_TYPE.get(selector_type)
    if direction is None:
        return HttpResponse(f"Unsupported interface selector type: {selector_type!r}", status=400)

    tenant_id_raw = request.session.get("current_tenant_id")
    if not tenant_id_raw:
        return HttpResponse("No tenant selected.", status=400)

    try:
        tenant_id = int(tenant_id_raw)
        interface_id = int(request.GET.get("interface_id", ""))
    except (TypeError, ValueError):
        return HttpResponse("Invalid tenant or interface selected.", status=400)

    try:
        interface, baseline, _baseline_by_key, changes = load_interface_filter_state(
            request.user, tenant_id, interface_id, direction
        )
    except DraftError as exc:
        return HttpResponse(str(exc), status=400)

    moved_keys = set(changes["moved"])
    selected_items = [
        {
            "selector_id": str(entry["filter_id"]),
            "name": entry["name"],
            "description": entry["description"],
            "enabled": entry["fields"]["enable"],
            "moved": entry["key"] in moved_keys,
        }
        for entry in build_interface_filter_changeset(baseline, changes)
        if entry["status"] != "removed"
    ]
    selected_ids = {item["selector_id"] for item in selected_items}

    # A filter added from the available list starts with the filter's own enable setting.
    available_items = [
        {
            "selector_id": str(filter_obj.id),
            "name": filter_obj.name,
            "description": filter_obj.description,
            "enabled": filter_obj.enable,
        }
        for filter_obj in Filter.objects.filter(tenant_id__in=[interface.device.tenant_id, GLOBAL_TENANT_ID]).order_by(
            "name"
        )
        if str(filter_obj.id) not in selected_ids
    ]

    return render(
        request,
        "partials/modals/_interface_filter_editor_modal.html",
        {
            "modal_title": f"Edit {INTERFACE_DIRECTION_LABELS[direction]} Filters",
            "selector_type": selector_type,
            "interface_direction": direction,
            "object_kind": "filters",
            "selected_items": selected_items,
            "available_items": available_items,
            "stage_url": reverse(
                "stage-interface-filters-view", kwargs={"interface_id": interface.id, "direction": direction}
            ),
        },
    )
