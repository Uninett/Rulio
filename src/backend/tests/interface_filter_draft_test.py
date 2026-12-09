import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from backend.objects.draft import Draft
from backend.objects.filters.filter import Filter
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.services import interface_filter_draft
from backend.services.draft import DraftError
from backend.services.filter_draft import (
    FilterDraftError,
    apply_all_drafts,
    discard_all_drafts,
    saved_filter_key,
    stage_filter_delete,
)
from backend.services.filter_objects.create_filter_objects import create_filter
from backend.services.interface_filter_draft import (
    INTERFACE_FILTER_DRAFT_SCOPES,
    apply_interface_filter_draft,
    build_interface_filter_changeset,
    discard_interface_filter_drafts,
    interface_filters_pending,
    load_interface_filter_state,
    stage_interface_filter_enable_toggle,
    stage_interface_filter_selection,
)
from backend.services.membership import add_filter_to_interface
from backend.services.tenant_objects.create_tenant_objects import create_device, create_interface
from constants import GLOBAL_TENANT_ID


@pytest.fixture
def interface_tenant(db, create_testing_tenant):
    return Tenant.objects.create(tenant_name="Interface draft tenant")


def make_interface(actor, tenant_id, name="iface-draft-device"):
    device = create_device(actor=actor, tenant_id=tenant_id, name=name, platform="juniper", description="")
    return create_interface(
        actor=actor, tenant_id=tenant_id, name="ge-0/0/0", description="", device_id=device.id, type=""
    )


@pytest.fixture
def interface(superuser, interface_tenant):
    return make_interface(superuser, interface_tenant.id)


# Filters a and b are linked "in" (a enabled at 1, b disabled at 2); c is not linked.
@pytest.fixture
def filters(superuser, interface_tenant, interface):
    created = [
        create_filter(actor=superuser, tenant_id=interface_tenant.id, name=name, description=f"{name} description")
        for name in ("iface-filter-a", "iface-filter-b", "iface-filter-c")
    ]
    for sequence, (filter_obj, enable) in enumerate([(created[0], True), (created[1], False)], start=1):
        add_filter_to_interface(
            actor=superuser,
            tenant_id=interface_tenant.id,
            filter_id=filter_obj.id,
            interface_id=interface.id,
            policy_sequence=sequence,
            enable=enable,
            direction="in",
        )
    return created


@pytest.fixture
def draft_args(superuser, interface_tenant, interface, filters):
    return {"actor": superuser, "tenant_id": interface_tenant.id, "interface_id": interface.id}


def key(filter_obj):
    return saved_filter_key(filter_obj.id)


def changeset_for(draft_args, direction="in"):
    _interface, baseline, _baseline_by_key, changes = load_interface_filter_state(
        draft_args["actor"], draft_args["tenant_id"], draft_args["interface_id"], direction
    )
    return build_interface_filter_changeset(baseline, changes)


def entry_for(changeset, row_key):
    return next(entry for entry in changeset if entry["key"] == row_key)


def saved_links(interface, direction="in"):
    return list(
        FilterInterface.objects.filter(interface=interface, direction=direction)
        .order_by("policy_sequence")
        .values_list("filter_id", "policy_sequence", "enable")
    )


def has_interface_draft(actor):
    return Draft.objects.filter(user=actor, scope__in=INTERFACE_FILTER_DRAFT_SCOPES.values()).exists()


def test_adding_a_filter_is_staged_until_the_draft_is_applied(draft_args, interface, filters):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(
        **draft_args,
        direction="in",
        selection=[(filter_a.id, True), (filter_b.id, False), (filter_c.id, True)],
        moved_ids=[filter_c.id],
    )

    entry = entry_for(changeset_for(draft_args), key(filter_c))
    assert entry["status"] == "added"
    assert entry["sequence"] == 3
    assert entry["name"] == "iface-filter-c"
    assert len(saved_links(interface)) == 2
    # The new link is stored under the filter's saved key, not a "filterdraft-" key.
    draft = Draft.objects.get(scope=INTERFACE_FILTER_DRAFT_SCOPES["in"])
    assert list(draft.changes["created"]) == [key(filter_c)]

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_b.id, 2, False), (filter_c.id, 3, True)]
    assert not has_interface_draft(draft_args["actor"])


def test_a_selection_equal_to_the_saved_list_stores_no_draft(draft_args, filters):
    filter_a, filter_b, _filter_c = filters
    stage_interface_filter_selection(
        **draft_args, direction="in", selection=[(filter_a.id, True), (filter_b.id, False)], moved_ids=[filter_a.id]
    )

    assert not has_interface_draft(draft_args["actor"])
    assert not interface_filters_pending(draft_args["actor"], draft_args["tenant_id"], draft_args["interface_id"])


def test_removing_a_filter_shows_it_where_it_was_and_deletes_the_link_on_save(draft_args, interface, filters):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(
        **draft_args,
        direction="in",
        selection=[(filter_a.id, True), (filter_b.id, False), (filter_c.id, True)],
        moved_ids=[],
    )
    apply_interface_filter_draft(**draft_args)

    stage_interface_filter_selection(
        **draft_args, direction="in", selection=[(filter_a.id, True), (filter_c.id, True)], moved_ids=[]
    )

    changeset = changeset_for(draft_args)
    assert [entry["key"] for entry in changeset] == [key(filter_a), key(filter_b), key(filter_c)]
    removed = entry_for(changeset, key(filter_b))
    assert removed["status"] == "removed"
    assert removed["previous_sequence"] == 2
    assert removed["sequence"] is None
    # Removing a filter renumbers the ones after it, but they weren't moved.
    assert entry_for(changeset, key(filter_c))["status"] == "unchanged"

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_c.id, 2, True)]


def test_only_the_dragged_filter_shows_a_sequence_change(draft_args, interface, filters):
    filter_a, filter_b, _filter_c = filters
    stage_interface_filter_selection(
        **draft_args, direction="in", selection=[(filter_b.id, False), (filter_a.id, True)], moved_ids=[filter_b.id]
    )

    changeset = changeset_for(draft_args)
    moved = entry_for(changeset, key(filter_b))
    assert (moved["moved"], moved["status"], moved["previous_sequence"], moved["sequence"]) == (True, "changed", 2, 1)
    assert entry_for(changeset, key(filter_a))["moved"] is False
    assert entry_for(changeset, key(filter_a))["status"] == "unchanged"

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_b.id, 1, False), (filter_a.id, 2, True)]


def test_toggling_enable_twice_leaves_no_draft(draft_args, filters):
    filter_a = filters[0]
    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_a))

    entry = entry_for(changeset_for(draft_args), key(filter_a))
    assert entry["enable_changed"] is True
    assert entry["fields"] == {"enable": False}

    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_a))

    assert not has_interface_draft(draft_args["actor"])


def test_a_toggled_enable_is_saved(draft_args, interface, filters):
    filter_a, filter_b, _filter_c = filters
    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_b))

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_b.id, 2, True)]


def test_an_added_filter_can_be_toggled_but_a_removed_one_can_not(draft_args, filters):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(
        **draft_args, direction="in", selection=[(filter_a.id, True), (filter_c.id, True)], moved_ids=[]
    )

    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_c))
    entry = entry_for(changeset_for(draft_args), key(filter_c))
    assert (entry["status"], entry["fields"]) == ("added", {"enable": False})

    with pytest.raises(DraftError):
        stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_b))


def test_directions_are_staged_separately(draft_args, interface, filters):
    filter_c = filters[2]
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, True)], moved_ids=[])

    assert all(entry["status"] == "unchanged" for entry in changeset_for(draft_args, "in"))
    assert entry_for(changeset_for(draft_args, "out"), key(filter_c))["status"] == "added"

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface, "out") == [(filter_c.id, 1, True)]
    assert len(saved_links(interface, "in")) == 2


@pytest.mark.parametrize("problem", ["other tenant", "duplicate", "direction"])
def test_an_invalid_selection_is_rejected(superuser, draft_args, filters, problem):
    filter_a = filters[0]
    selection = [(filter_a.id, True)]
    direction = "in"
    if problem == "other tenant":
        other_tenant = Tenant.objects.create(tenant_name="Other interface draft tenant")
        other_filter = create_filter(actor=superuser, tenant_id=other_tenant.id, name="other-filter", description="")
        selection.append((other_filter.id, True))
    elif problem == "duplicate":
        selection.append((filter_a.id, False))
    else:
        direction = "sideways"

    with pytest.raises(DraftError):
        stage_interface_filter_selection(**draft_args, direction=direction, selection=selection, moved_ids=[])

    assert not has_interface_draft(draft_args["actor"])


def test_a_global_filter_can_be_added(superuser, draft_args, interface, filters):
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="global-iface", description="")
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(global_filter.id, True)], moved_ids=[])

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface, "out") == [(global_filter.id, 1, True)]


def test_a_tenant_admin_can_add_a_global_filter(superuser, interface_tenant, interface, filters):
    tenant_admin = get_user_model().objects.create_user(username="iface-global-filter-admin", password="x")
    TenantUserMember.objects.create(user=tenant_admin, tenant=interface_tenant, role=TenantUserMember.TenantRole.ADMIN)
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="global-for-admin", description="")
    admin_args = {"actor": tenant_admin, "tenant_id": interface_tenant.id, "interface_id": interface.id}

    stage_interface_filter_selection(**admin_args, direction="out", selection=[(global_filter.id, True)], moved_ids=[])
    apply_interface_filter_draft(**admin_args)

    assert saved_links(interface, "out") == [(global_filter.id, 1, True)]


def test_an_interface_in_another_tenant_is_not_found(superuser, draft_args, filters):
    other_tenant = Tenant.objects.create(tenant_name="Other interface tenant")
    other_interface = make_interface(superuser, other_tenant.id, name="other-device")
    tenant_admin = get_user_model().objects.create_user(username="other-interface-admin")
    TenantUserMember.objects.create(
        user=tenant_admin, tenant_id=draft_args["tenant_id"], role=TenantUserMember.TenantRole.ADMIN
    )

    with pytest.raises(DraftError, match="Interface not found."):
        stage_interface_filter_selection(
            **{**draft_args, "actor": tenant_admin, "interface_id": other_interface.id},
            direction="in",
            selection=[(filters[0].id, True)],
            moved_ids=[],
        )


def test_a_filter_deleted_after_it_was_added_is_dropped_from_the_draft(draft_args, interface, filters):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(
        **draft_args,
        direction="in",
        selection=[(filter_c.id, True), (filter_a.id, True), (filter_b.id, False)],
        moved_ids=[filter_c.id],
    )
    Filter.objects.filter(id=filter_c.id).delete()

    # Without filter_c the list is the saved one again, so the table and the editor show no changes.
    assert [entry["key"] for entry in changeset_for(draft_args)] == [key(filter_a), key(filter_b)]
    assert all(entry["status"] == "unchanged" for entry in changeset_for(draft_args))
    assert not interface_filters_pending(draft_args["actor"], draft_args["tenant_id"], draft_args["interface_id"])

    # The editor's next Apply (without filter_c) and saving both work.
    stage_interface_filter_selection(
        **draft_args, direction="in", selection=[(filter_b.id, False), (filter_a.id, True)], moved_ids=[filter_b.id]
    )
    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_b.id, 1, False), (filter_a.id, 2, True)]


# Fails when the "out" direction is written, to check what a failing save leaves behind.
@pytest.fixture
def failing_out_direction(monkeypatch):
    real_add = interface_filter_draft.add_filter_to_interface

    def add_filter_to_interface(**kwargs):
        if kwargs["direction"] == "out":
            raise DraftError("Out direction failed.")
        return real_add(**kwargs)

    monkeypatch.setattr(interface_filter_draft, "add_filter_to_interface", add_filter_to_interface)


def test_both_directions_are_saved_in_one_transaction(draft_args, interface, filters, failing_out_direction):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(**draft_args, direction="in", selection=[(filter_a.id, True)], moved_ids=[])
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, True)], moved_ids=[])

    with pytest.raises(DraftError):
        apply_interface_filter_draft(**draft_args)

    # The "in" change was rolled back with the failing "out" change, and both drafts are kept.
    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_b.id, 2, False)]
    assert Draft.objects.filter(scope__in=INTERFACE_FILTER_DRAFT_SCOPES.values()).count() == 2


def test_a_link_removed_by_someone_else_stays_in_the_users_list(draft_args, interface, filters):
    filter_a, filter_b, _filter_c = filters
    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_b))
    FilterInterface.objects.filter(interface=interface, filter=filter_b).delete()

    assert entry_for(changeset_for(draft_args), key(filter_b))["status"] == "added"

    apply_interface_filter_draft(**draft_args)

    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_b.id, 2, True)]


def test_a_user_without_write_access_can_not_stage_or_save(interface_tenant, draft_args, filters):
    member = get_user_model().objects.create_user(username="iface-draft-member", password="x")
    TenantUserMember.objects.create(user=member, tenant=interface_tenant, role=TenantUserMember.TenantRole.MEMBER)
    member_args = {**draft_args, "actor": member}

    with pytest.raises(PermissionDenied):
        stage_interface_filter_selection(**member_args, direction="in", selection=[], moved_ids=[])
    with pytest.raises(PermissionDenied):
        stage_interface_filter_enable_toggle(**member_args, direction="in", key=key(filters[0]))
    with pytest.raises(PermissionDenied):
        apply_interface_filter_draft(**member_args)


def test_a_tenant_admin_can_not_change_a_global_device(superuser, interface_tenant, filters):
    tenant_admin = get_user_model().objects.create_user(username="iface-draft-admin", password="x")
    TenantUserMember.objects.create(user=tenant_admin, tenant=interface_tenant, role=TenantUserMember.TenantRole.ADMIN)
    global_interface = make_interface(superuser, GLOBAL_TENANT_ID, name="global-iface-device")

    with pytest.raises(DraftError, match="Interface not found."):
        stage_interface_filter_selection(
            actor=tenant_admin,
            tenant_id=interface_tenant.id,
            interface_id=global_interface.id,
            direction="in",
            selection=[(filters[0].id, True)],
            moved_ids=[],
        )


def test_discard_removes_both_directions(draft_args, filters):
    filter_c = filters[2]
    stage_interface_filter_selection(**draft_args, direction="in", selection=[(filter_c.id, True)], moved_ids=[])
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, True)], moved_ids=[])

    discard_interface_filter_drafts(draft_args["actor"], draft_args["tenant_id"], draft_args["interface_id"])

    assert not has_interface_draft(draft_args["actor"])


"""
====================================================================
Save All / Discard All
====================================================================
"""


def test_save_all_saves_interface_filter_drafts(draft_args, interface, filters):
    filter_c = filters[2]
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, False)], moved_ids=[])

    apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])

    assert saved_links(interface, "out") == [(filter_c.id, 1, False)]
    assert not has_interface_draft(draft_args["actor"])


def test_save_all_refuses_adding_a_filter_that_is_deleted_in_the_same_save(draft_args, interface, filters):
    filter_c = filters[2]
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, True)], moved_ids=[])
    stage_filter_delete(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"], key=key(filter_c))

    with pytest.raises(FilterDraftError, match="iface-filter-c"):
        apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])

    assert Filter.objects.filter(id=filter_c.id).exists()
    assert saved_links(interface, "out") == []


def test_save_all_removes_saved_links_of_a_deleted_filter(draft_args, interface, filters):
    filter_a, filter_b, _filter_c = filters
    stage_interface_filter_enable_toggle(**draft_args, direction="in", key=key(filter_b))
    stage_filter_delete(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"], key=key(filter_b))

    apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])

    assert not Filter.objects.filter(id=filter_b.id).exists()
    assert saved_links(interface) == [(filter_a.id, 1, True)]
    assert not has_interface_draft(draft_args["actor"])


def test_save_all_numbers_the_links_after_a_reorder_and_a_filter_delete(draft_args, interface, filters):
    filter_a, filter_b, filter_c = filters
    stage_interface_filter_selection(
        **draft_args,
        direction="in",
        selection=[(filter_c.id, True), (filter_b.id, False), (filter_a.id, True)],
        moved_ids=[filter_c.id],
    )
    apply_interface_filter_draft(**draft_args)
    # Saved: c=1, b=2, a=3. The interface draft saves a=1, b=2, c=3, and the filter draft then deletes b.
    stage_interface_filter_selection(
        **draft_args,
        direction="in",
        selection=[(filter_a.id, True), (filter_b.id, False), (filter_c.id, True)],
        moved_ids=[filter_a.id],
    )
    stage_filter_delete(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"], key=key(filter_b))

    apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])

    assert saved_links(interface) == [(filter_a.id, 1, True), (filter_c.id, 2, True)]


def test_save_all_drops_drafts_of_a_deleted_interface(draft_args, interface, filters):
    stage_interface_filter_selection(**draft_args, direction="in", selection=[], moved_ids=[])
    interface.device.delete()

    apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])

    assert not has_interface_draft(draft_args["actor"])


def test_save_all_names_the_interface_when_it_fails(draft_args, interface, filters, failing_out_direction):
    filter_c = filters[2]
    stage_interface_filter_selection(**draft_args, direction="out", selection=[(filter_c.id, True)], moved_ids=[])

    with pytest.raises(DraftError, match=f"Interface '{interface.name}': Out direction failed."):
        apply_all_drafts(actor=draft_args["actor"], tenant_id=draft_args["tenant_id"])


def test_discard_all_removes_interface_filter_drafts(draft_args, filters):
    stage_interface_filter_selection(**draft_args, direction="in", selection=[], moved_ids=[])

    discard_all_drafts(draft_args["actor"], draft_args["tenant_id"])

    assert not has_interface_draft(draft_args["actor"])
