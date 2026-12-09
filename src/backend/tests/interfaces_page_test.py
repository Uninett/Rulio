import re

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from backend.objects.draft import Draft
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.services.filter_objects.create_filter_objects import create_filter
from backend.services.interface_filter_draft import (
    INTERFACE_FILTER_DRAFT_SCOPES,
    stage_interface_filter_enable_toggle,
    stage_interface_filter_selection,
)
from backend.services.membership import add_filter_to_interface
from backend.services.tenant_objects.create_tenant_objects import create_device, create_interface


# A tenant with an interface whose "in" direction has filters a (enabled) and b (disabled); c is not linked.
@pytest.fixture
def interface_page(db, create_testing_tenant, superuser):
    tenant = Tenant.objects.create(tenant_name="Interface page tenant")
    device = create_device(
        actor=superuser, tenant_id=tenant.id, name="iface-page-device", platform="juniper", description=""
    )
    interface = create_interface(
        actor=superuser, tenant_id=tenant.id, name="ge-0/0/1", description="", device_id=device.id, type=""
    )
    filters = [
        create_filter(actor=superuser, tenant_id=tenant.id, name=name, description="")
        for name in ("page-filter-a", "page-filter-b", "page-filter-c")
    ]
    for sequence, (filter_obj, enable) in enumerate([(filters[0], True), (filters[1], False)], start=1):
        add_filter_to_interface(
            actor=superuser,
            tenant_id=tenant.id,
            filter_id=filter_obj.id,
            interface_id=interface.id,
            policy_sequence=sequence,
            enable=enable,
            direction="in",
        )
    return tenant, interface, filters


def logged_in_client(user, tenant):
    logged_in = Client()
    logged_in.force_login(user)
    assert logged_in.get(f"/api/set_tenant?tenant_id={tenant.id}").status_code == 200
    return logged_in


@pytest.fixture
def page_client(superuser, interface_page):
    tenant, _interface, _filters = interface_page
    return logged_in_client(superuser, tenant)


def draft_args(superuser, interface_page):
    tenant, interface, _filters = interface_page
    return {"actor": superuser, "tenant_id": tenant.id, "interface_id": interface.id}


def stage_url(interface, direction="in"):
    return reverse("stage-interface-filters-view", kwargs={"interface_id": interface.id, "direction": direction})


def toggle_url(interface, filter_obj, direction="in"):
    return reverse(
        "toggle-interface-filter-enable-view",
        kwargs={"interface_id": interface.id, "direction": direction, "row_key": f"filter-{filter_obj.id}"},
    )


def page_html(page_client, interface):
    return page_client.get(reverse("interface-view", kwargs={"interface_id": interface.id})).content.decode()


# The opening tag of the filter row for filter_obj.
def filter_row(html, filter_obj):
    match = re.search(rf'<div class="objects-interface-table-row[^"]*"\s+data-filter-id="{filter_obj.id}">', html)
    assert match, f"No row for filter {filter_obj.id}"
    return match.group(0)


def saved_links(interface, direction="in"):
    return list(
        FilterInterface.objects.filter(interface=interface, direction=direction)
        .order_by("policy_sequence")
        .values_list("filter_id", "policy_sequence", "enable")
    )


def has_interface_draft():
    return Draft.objects.filter(scope__in=INTERFACE_FILTER_DRAFT_SCOPES.values()).exists()


def test_interface_draft_urls_only_accept_post(page_client, interface_page):
    _tenant, interface, filters = interface_page
    urls = [
        stage_url(interface),
        toggle_url(interface, filters[0]),
        reverse("save-interface-filter-draft-view", kwargs={"interface_id": interface.id}),
        reverse("discard-interface-filter-draft-view", kwargs={"interface_id": interface.id}),
    ]
    for url in urls:
        assert page_client.get(url).status_code == 405, url


def test_staging_a_selection_shows_it_without_saving(page_client, interface_page):
    _tenant, interface, (filter_a, filter_b, filter_c) = interface_page

    response = page_client.post(
        stage_url(interface),
        {"filters": f"{filter_b.id}:false,{filter_a.id}:true,{filter_c.id}:true", "moved": f"{filter_b.id}"},
    )

    assert response.status_code == 204
    assert len(saved_links(interface)) == 2
    html = page_html(page_client, interface)
    assert "row-diff-added" in filter_row(html, filter_c)
    assert "row-diff-changed" in filter_row(html, filter_b)
    assert 'title="Moved from position 2 to 1"' in html
    assert '<span class="draft-seq-previous">2 → </span>1' in html
    # filter_a was pushed down, not dragged, so it isn't marked.
    assert "row-diff" not in filter_row(html, filter_a)


def test_a_removed_filter_is_shown_read_only_and_not_counted(page_client, superuser, interface_page):
    _tenant, interface, (filter_a, filter_b, _filter_c) = interface_page
    stage_interface_filter_selection(
        **draft_args(superuser, interface_page), direction="in", selection=[(filter_a.id, True)], moved_ids=[]
    )

    html = page_html(page_client, interface)
    assert "row-diff-removed" in filter_row(html, filter_b)
    removed_row = html[html.index(filter_row(html, filter_b)) :]
    toggle = removed_row[removed_row.index("<button") : removed_row.index(">", removed_row.index("<button"))]
    assert "disabled" in toggle
    # The Ingoing count is the filters left after saving.
    count_cell = re.search(
        r'data-interface-filter-count="in"[^>]*>\s*<span class="cell-text truncate" title="(\d+)"', html
    )
    assert count_cell.group(1) == "1"


def test_toggling_enable_marks_the_row(page_client, interface_page):
    _tenant, interface, (filter_a, _filter_b, _filter_c) = interface_page

    response = page_client.post(toggle_url(interface, filter_a))

    assert response.status_code == 204
    html = page_html(page_client, interface)
    assert "row-diff-enabled-off" in filter_row(html, filter_a)
    assert 'title="Changed from Enabled to Disabled"' in html
    assert FilterInterface.objects.get(interface=interface, filter=filter_a).enable is True


def test_an_unknown_direction_is_rejected(page_client, interface_page):
    _tenant, interface, (filter_a, _filter_b, _filter_c) = interface_page

    response = page_client.post(stage_url(interface, "sideways"), {"filters": f"{filter_a.id}:true"})

    assert response.status_code == 400
    assert b"Unknown direction" in response.content


def test_an_invalid_selection_returns_the_message(page_client, interface_page):
    _tenant, interface, _filters = interface_page

    response = page_client.post(stage_url(interface), {"filters": "abc"})

    assert response.status_code == 400
    assert b"Invalid filter selection." in response.content


def test_saving_writes_the_draft(page_client, superuser, interface_page):
    _tenant, interface, (filter_a, _filter_b, filter_c) = interface_page
    stage_interface_filter_selection(
        **draft_args(superuser, interface_page),
        direction="in",
        selection=[(filter_c.id, True), (filter_a.id, False)],
        moved_ids=[],
    )

    response = page_client.post(reverse("save-interface-filter-draft-view", kwargs={"interface_id": interface.id}))

    assert response.status_code == 204
    assert saved_links(interface) == [(filter_c.id, 1, True), (filter_a.id, 2, False)]
    assert not has_interface_draft()


def test_discarding_removes_the_draft(page_client, superuser, interface_page):
    _tenant, interface, (filter_a, _filter_b, _filter_c) = interface_page
    stage_interface_filter_enable_toggle(
        **draft_args(superuser, interface_page), direction="in", key=f"filter-{filter_a.id}"
    )

    response = page_client.post(reverse("discard-interface-filter-draft-view", kwargs={"interface_id": interface.id}))

    assert response.status_code == 204
    assert not has_interface_draft()


def test_a_user_without_write_access_is_refused(interface_page):
    tenant, interface, (filter_a, _filter_b, _filter_c) = interface_page
    member = get_user_model().objects.create_user(username="iface-page-member", password="x")
    TenantUserMember.objects.create(user=member, tenant=tenant, role=TenantUserMember.TenantRole.MEMBER)
    member_client = logged_in_client(member, tenant)

    toggle_response = member_client.post(toggle_url(interface, filter_a))
    stage_response = member_client.post(stage_url(interface), {"filters": f"{filter_a.id}:false"})

    assert toggle_response.status_code == 403
    assert b"permission" in toggle_response.content
    assert stage_response.status_code == 403
    assert not has_interface_draft()


def test_toggling_an_unknown_filter_or_direction_returns_the_message(page_client, interface_page):
    _tenant, interface, (filter_a, _filter_b, filter_c) = interface_page

    not_linked = page_client.post(toggle_url(interface, filter_c))
    bad_key = page_client.post(
        reverse(
            "toggle-interface-filter-enable-view",
            kwargs={"interface_id": interface.id, "direction": "in", "row_key": "filter-999999"},
        )
    )
    bad_direction = page_client.post(toggle_url(interface, filter_a, direction="sideways"))

    for response in (not_linked, bad_key):
        assert response.status_code == 400
        assert b"Filter not found." in response.content
    assert bad_direction.status_code == 400
    assert b"Unknown direction" in bad_direction.content
    assert not has_interface_draft()


def test_a_moved_only_selection_round_trips_through_stage(page_client, interface_page):
    _tenant, interface, (filter_a, filter_b, filter_c) = interface_page

    # filter_c is not in the selection, so its moved id is ignored.
    response = page_client.post(
        stage_url(interface),
        {"filters": f"{filter_b.id}:false,{filter_a.id}:true", "moved": f"{filter_b.id},{filter_c.id}"},
    )

    assert response.status_code == 204
    draft = Draft.objects.get(scope=INTERFACE_FILTER_DRAFT_SCOPES["in"])
    assert draft.changes["order"] == [f"filter-{filter_b.id}", f"filter-{filter_a.id}"]
    assert draft.changes["moved"] == [f"filter-{filter_b.id}"]
    assert (draft.changes["created"], draft.changes["updated"], draft.changes["deleted"]) == ({}, {}, [])
    html = page_html(page_client, interface)
    assert "row-diff-changed" in filter_row(html, filter_b)
    assert "row-diff" not in filter_row(html, filter_a)

    # Dragging back to the saved order leaves no draft.
    page_client.post(
        stage_url(interface), {"filters": f"{filter_a.id}:true,{filter_b.id}:false", "moved": f"{filter_b.id}"}
    )
    assert not has_interface_draft()

    page_client.post(
        stage_url(interface), {"filters": f"{filter_b.id}:false,{filter_a.id}:true", "moved": f"{filter_b.id}"}
    )
    save = page_client.post(reverse("save-interface-filter-draft-view", kwargs={"interface_id": interface.id}))
    assert save.status_code == 204
    assert saved_links(interface) == [(filter_b.id, 1, False), (filter_a.id, 2, True)]


def test_the_page_has_one_set_of_draft_buttons(page_client, interface_page):
    _tenant, interface, _filters = interface_page

    html = page_html(page_client, interface)

    assert html.count("generate-config-btn") == 1
    assert html.count("draft-save-btn") == 1


def test_page_buttons_follow_the_draft(page_client, superuser, interface_page):
    _tenant, interface, (filter_a, _filter_b, _filter_c) = interface_page

    html = page_html(page_client, interface)
    assert 'data-has-unsaved-changes="false"' in html
    assert 'id="interfaces-table"' in html
    assert f'data-content-url="{reverse("interface-view", kwargs={"interface_id": interface.id})}"' in html
    assert (
        f'data-discard-url="{reverse("discard-interface-filter-draft-view", kwargs={"interface_id": interface.id})}"'
        in html
    )
    assert re.search(r'class="btn btn-save draft-save-btn"\s+disabled', html)

    stage_interface_filter_enable_toggle(
        **draft_args(superuser, interface_page), direction="in", key=f"filter-{filter_a.id}"
    )

    html = page_html(page_client, interface)
    assert 'data-has-unsaved-changes="true"' in html
    assert not re.search(r'class="btn btn-save draft-save-btn"\s+disabled', html)


def test_page_content_refresh_returns_the_content_partial(page_client, interface_page):
    _tenant, interface, _filters = interface_page

    response = page_client.get(reverse("interface-view", kwargs={"interface_id": interface.id}), HTTP_HX_REQUEST="true")

    content = response.content.decode()
    assert response.status_code == 200
    assert 'id="interfaces-table"' in content
    assert "<html" not in content


def test_selector_modal_shows_the_draft(page_client, superuser, interface_page):
    _tenant, interface, (filter_a, filter_b, filter_c) = interface_page
    stage_interface_filter_selection(
        **draft_args(superuser, interface_page),
        direction="in",
        selection=[(filter_c.id, False), (filter_a.id, True)],
        moved_ids=[filter_c.id],
    )

    response = page_client.get(
        f"{reverse('interface-selector-modal', kwargs={'selector_type': 'ingoing_filter'})}?interface_id={interface.id}"
    )

    html = response.content.decode()
    assert response.status_code == 200
    selected = html[html.index("membership-list-selected") :]
    available = html[html.index("membership-list-available") : html.index("membership-list-selected")]
    assert selected.index(f'data-id="{filter_c.id}"') < selected.index(f'data-id="{filter_a.id}"')
    item_c = selected[selected.index(f'data-id="{filter_c.id}"') :]
    item_c = item_c[: item_c.index(">")]
    assert 'data-enabled="false"' in item_c
    assert 'data-moved="true"' in item_c
    assert f'data-id="{filter_b.id}"' in available
    assert f'data-stage-url="{stage_url(interface)}"' in html


def test_selector_modal_needs_an_interface(page_client, interface_page):
    response = page_client.get(reverse("interface-selector-modal", kwargs={"selector_type": "ingoing_filter"}))

    assert response.status_code == 400
