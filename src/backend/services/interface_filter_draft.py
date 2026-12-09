from django.core.exceptions import PermissionDenied
from django.db import transaction

from backend.objects.draft import Draft
from backend.objects.filters.filter import Filter
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.interface import Interface
from backend.services.draft import (
    DraftError,
    build_ordered_changeset,
    changes_pending,
    current_order,
    default_order,
    discard_draft,
    effective_fields,
    empty_ordered_changes,
    get_changes,
    get_draft,
    require_editable_row,
    saved_key,
    set_row_fields,
    store_changes,
)
from backend.services.helper_user_tenant import can_access_device, can_write_tenant, require_read_tenant
from backend.services.membership import add_filter_to_interface
from constants import GLOBAL_TENANT_ID

"""
Unsaved changes to the Ingoing and Outgoing filter lists of an interface (its FilterInterface links).

Each direction is an ordered list, stored like the rules of a filter: one Draft per (user, tenant, direction scope,
interface id). Rows are keyed by the linked filter, "filter-<id>". A filter newly linked in a direction is stored in
changes["created"] under that same saved key, since it links a filter that already exists. So "created" means
"link added" here, and is_new_key can't be used to tell added links apart.
"""

INTERFACE_FILTER_DRAFT_SCOPES = {
    "in": "interface_filters_in",
    "out": "interface_filters_out",
}
INTERFACE_DIRECTION_LABELS = {"in": "Ingoing", "out": "Outgoing"}

INTERFACE_FILTER_FIELDS = ("enable",)


"""
====================================================================
Interface
====================================================================
"""


def require_direction(direction: str) -> None:
    if direction not in INTERFACE_FILTER_DRAFT_SCOPES:
        raise DraftError(f"Unknown direction: {direction!r}.")


def get_tenant_interface(actor, tenant_id: int, interface_id: int) -> Interface:
    require_read_tenant(actor, tenant_id)
    interface = Interface.objects.select_related("device").filter(id=interface_id).first()
    if interface is None or not can_access_device(actor, tenant_id, interface.device.tenant_id):
        raise DraftError("Interface not found.")
    return interface


# The filter links belong to the interface, so writing needs write access to the device's tenant.
def require_write_interface(actor, interface: Interface) -> None:
    if not can_write_tenant(actor, interface.device.tenant_id):
        raise PermissionDenied("You do not have permission to modify this interface.")


"""
====================================================================
Baseline (the saved filter links)
====================================================================
"""


def filter_id_from_key(key: str) -> int:
    return int(key.split("-", 1)[1])


# The saved links of one direction, in policy order. "tenant_id" is the device's tenant, since that is who may
# change the links, and filter_tenant_id the linked filter's own tenant.
def load_baseline_interface_filters(interface: Interface, direction: str) -> list[dict]:
    links = (
        FilterInterface.objects.filter(
            interface_direction__interface_id=interface.id, interface_direction__direction=direction
        )
        .select_related("filter")
        .order_by("policy_sequence", "id")
    )
    return [
        {
            "key": saved_key("filter", link.filter_id),
            "filter_id": link.filter_id,
            "tenant_id": interface.device.tenant_id,
            "filter_tenant_id": link.filter.tenant_id,
            "name": link.filter.name,
            "description": link.filter.description or "",
            "fields": {"enable": link.enable},
        }
        for link in links
    ]


"""
====================================================================
Draft Storage
====================================================================
"""


def get_interface_filter_changes(actor, tenant_id: int, interface_id: int, direction: str) -> dict:
    changes = get_changes(actor, tenant_id, INTERFACE_FILTER_DRAFT_SCOPES[direction], interface_id)
    return {**empty_ordered_changes(), **changes}


def _store_interface_filter_changes(actor, tenant_id: int, interface_id: int, direction: str, changes: dict) -> None:
    store_changes(actor, tenant_id, INTERFACE_FILTER_DRAFT_SCOPES[direction], interface_id, changes)


def discard_interface_filter_drafts(actor, tenant_id: int, interface_id: int) -> None:
    for scope in INTERFACE_FILTER_DRAFT_SCOPES.values():
        discard_draft(actor, tenant_id, scope, interface_id)


# Every interface filter draft of the user in the tenant, for Save All and Discard All.
def interface_filter_drafts(actor, tenant_id: int):
    return Draft.objects.filter(user=actor, tenant_id=tenant_id, scope__in=INTERFACE_FILTER_DRAFT_SCOPES.values())


# Links changed by someone else since the draft was made are matched up with the saved links again: a link the
# draft adds that is now saved becomes an edit of it, and a saved link the draft keeps or removes that is gone is
# added again or dropped, so the draft stays the list the user picked. A filter deleted since then is dropped
# from the draft, as if it had never been added, so the table, the editor and saving all leave it out.
def _reconcile_with_baseline(baseline: list[dict], baseline_by_key: dict, changes: dict) -> None:
    for key in [key for key in changes["created"] if key in baseline_by_key]:
        set_row_fields(key, changes["created"].pop(key), baseline_by_key, changes)

    for key in [key for key in changes["updated"] if key not in baseline_by_key]:
        changes["created"][key] = changes["updated"].pop(key)

    changes["deleted"] = [key for key in changes["deleted"] if key in baseline_by_key]

    existing_ids = set(
        Filter.objects.filter(id__in=[filter_id_from_key(key) for key in changes["created"]]).values_list(
            "id", flat=True
        )
    )
    gone = {key for key in changes["created"] if filter_id_from_key(key) not in existing_ids}
    if not gone:
        return

    for key in gone:
        changes["created"].pop(key)
    changes["moved"] = [key for key in changes["moved"] if key not in gone]
    if changes["order"] is not None:
        changes["order"] = [key for key in changes["order"] if key not in gone]
        # Without the dropped filter the list can be back in its saved order, so nothing is moved any more.
        if changes["order"] == default_order(baseline, changes):
            changes["order"] = None
            changes["moved"] = []


# The interface, the saved links of the direction and the user's changes to them.
def load_interface_filter_state(actor, tenant_id: int, interface_id: int, direction: str):
    require_direction(direction)
    interface = get_tenant_interface(actor, tenant_id, interface_id)
    baseline = load_baseline_interface_filters(interface, direction)
    baseline_by_key = {row["key"]: row for row in baseline}
    changes = get_interface_filter_changes(actor, tenant_id, interface_id, direction)
    _reconcile_with_baseline(baseline, baseline_by_key, changes)
    return interface, baseline, baseline_by_key, changes


def interface_filters_pending(actor, tenant_id: int, interface_id: int) -> bool:
    return any(
        changes_pending(load_interface_filter_state(actor, tenant_id, interface_id, direction)[3])
        for direction in INTERFACE_FILTER_DRAFT_SCOPES
    )


"""
====================================================================
Staging Changes
====================================================================
"""


# Replaces the direction's list with selection, a list of (filter_id, enabled) in policy order, as picked in the
# filter editor. moved_ids are the filters the user dragged there. A selection equal to the saved list stores no draft.
def stage_interface_filter_selection(
    *, actor, tenant_id: int, interface_id: int, direction: str, selection: list[tuple[int, bool]], moved_ids
) -> None:
    interface, baseline, baseline_by_key, _changes = load_interface_filter_state(
        actor, tenant_id, interface_id, direction
    )
    require_write_interface(actor, interface)

    keys = [saved_key("filter", filter_id) for filter_id, _enabled in selection]
    if len(set(keys)) != len(keys):
        raise DraftError("A filter can only be selected once per direction.")

    # Saved links may remain, but new links must use the device owner's or a global filter.
    added_ids = {filter_id_from_key(key) for key in keys if key not in baseline_by_key}
    found = Filter.objects.filter(
        id__in=added_ids, tenant_id__in=[interface.device.tenant_id, GLOBAL_TENANT_ID]
    ).count()
    if found != len(added_ids):
        raise DraftError("Invalid filter selection. Refresh the page and try again.")

    changes = empty_ordered_changes()
    for key, (_filter_id, enabled) in zip(keys, selection, strict=True):
        if key in baseline_by_key:
            set_row_fields(key, {"enable": enabled}, baseline_by_key, changes)
        else:
            changes["created"][key] = {"enable": enabled}
    selected = set(keys)
    changes["deleted"] = [row["key"] for row in baseline if row["key"] not in selected]

    if keys != default_order(baseline, changes):
        changes["order"] = keys
        moved_keys = {saved_key("filter", filter_id) for filter_id in moved_ids}
        changes["moved"] = [key for key in keys if key in moved_keys]

    _store_interface_filter_changes(actor, tenant_id, interface_id, direction, changes)


def stage_interface_filter_enable_toggle(*, actor, tenant_id: int, interface_id: int, direction: str, key: str) -> None:
    interface, _baseline, baseline_by_key, changes = load_interface_filter_state(
        actor, tenant_id, interface_id, direction
    )
    require_write_interface(actor, interface)
    require_editable_row(actor, key, baseline_by_key, changes, "filter")

    fields = {**effective_fields(key, baseline_by_key, changes)}
    fields["enable"] = not fields["enable"]

    set_row_fields(key, fields, baseline_by_key, changes)
    _store_interface_filter_changes(actor, tenant_id, interface_id, direction, changes)


"""
====================================================================
Changeset (the differences between the saved links and the draft)
====================================================================
"""


# One entry per filter in display order, as build_ordered_changeset, plus the filter's id, name and description.
# Filters deleted since they were added are already dropped by _reconcile_with_baseline; "Deleted filter" only
# covers one deleted between loading the draft and this call.
def build_interface_filter_changeset(baseline: list[dict], changes: dict) -> list[dict]:
    baseline_by_key = {row["key"]: row for row in baseline}
    added_filters = Filter.objects.in_bulk([filter_id_from_key(key) for key in changes["created"]])

    changeset = []
    for entry in build_ordered_changeset(baseline, changes, INTERFACE_FILTER_FIELDS):
        filter_id = filter_id_from_key(entry["key"])
        saved_row = baseline_by_key.get(entry["key"])
        filter_obj = added_filters.get(filter_id)
        if saved_row:
            name, description = saved_row["name"], saved_row["description"]
        elif filter_obj:
            name, description = filter_obj.name, filter_obj.description or ""
        else:
            name, description = "Deleted filter", ""
        changeset.append({**entry, "filter_id": filter_id, "name": name, "description": description})
    return changeset


"""
====================================================================
Saving
====================================================================
"""


# Writes both directions' drafts of the interface in one transaction, so either every change is saved or none are.
# The kept links are numbered 1..n in the draft's order.
@transaction.atomic
def apply_interface_filter_draft(*, actor, tenant_id: int, interface_id: int) -> None:
    interface = get_tenant_interface(actor, tenant_id, interface_id)
    require_write_interface(actor, interface)

    for direction, scope in INTERFACE_FILTER_DRAFT_SCOPES.items():
        draft = get_draft(actor, tenant_id, scope, interface_id)
        if draft is None:
            continue

        _interface, baseline, baseline_by_key, changes = load_interface_filter_state(
            actor, tenant_id, interface_id, direction
        )
        order = current_order(baseline, changes)

        # Filters deleted before the save are already dropped from the draft; this catches one deleted during it.
        added_ids = {filter_id_from_key(key) for key in changes["created"]}
        found = Filter.objects.filter(
            id__in=added_ids, tenant_id__in=[interface.device.tenant_id, GLOBAL_TENANT_ID]
        ).count()
        if found != len(added_ids):
            raise DraftError(
                f"A filter added to the {INTERFACE_DIRECTION_LABELS[direction]} filters no longer exists. "
                "Edit the filters and save again."
            )

        links = FilterInterface.objects.filter(
            interface_direction__interface_id=interface.id, interface_direction__direction=direction
        )
        links.filter(filter_id__in=[filter_id_from_key(key) for key in changes["deleted"]]).delete()

        for key, fields in changes["created"].items():
            # Sequence 0 appends the link; every link is numbered below.
            add_filter_to_interface(
                actor=actor,
                tenant_id=interface.device.tenant_id,
                filter_id=filter_id_from_key(key),
                interface_id=interface.id,
                policy_sequence=0,
                enable=fields["enable"],
                direction=direction,
            )

        for sequence, key in enumerate(order, start=1):
            links.filter(filter_id=filter_id_from_key(key)).update(
                policy_sequence=sequence, enable=effective_fields(key, baseline_by_key, changes)["enable"]
            )

        draft.delete()


# Saves the interface filter drafts of every interface the user changed in the tenant, for Save All.
# Drafts of deleted interfaces can't be saved anywhere and are dropped.
def apply_all_interface_filter_drafts(*, actor, tenant_id: int) -> None:
    interface_ids = sorted(set(interface_filter_drafts(actor, tenant_id).values_list("scope_id", flat=True)))
    for interface_id in interface_ids:
        interface = Interface.objects.select_related("device").filter(id=interface_id).first()
        if interface is None:
            discard_interface_filter_drafts(actor, tenant_id, interface_id)
            continue
        if not can_access_device(actor, tenant_id, interface.device.tenant_id):
            raise DraftError(f"Interface '{interface.name}' is no longer accessible.")

        # The message names the interface, since the user saved several pages' changes at once.
        try:
            apply_interface_filter_draft(actor=actor, tenant_id=tenant_id, interface_id=interface_id)
        except DraftError as exc:
            raise DraftError(f"Interface '{interface.name}': {exc}") from exc
