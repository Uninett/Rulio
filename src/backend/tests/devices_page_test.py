import json
from html.parser import HTMLParser

import pytest
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse

from backend.objects.tenant_objects.device import Device
from backend.objects.tenant_objects.interface import Interface
from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.services.attribute_objects.create_attribute_objects import create_tag
from backend.services.tenant_objects.create_tenant_objects import create_device, create_device_group, create_interface
from backend.views.devices_page import InterfaceFields, parse_interface_fields, sync_device_interfaces


@pytest.fixture
def device_with_interfaces(authenticated_user_and_tenant_id):
    user, tenant_id = authenticated_user_and_tenant_id
    device = create_device(
        actor=user,
        tenant_id=tenant_id,
        name="Test_Device_Interfaces",
        platform="juniper",
        description="Device used to test interface syncing",
    )
    for name in ("eth0", "eth1"):
        create_interface(
            actor=user,
            tenant_id=tenant_id,
            name=name,
            description="",
            device_id=device.id,
            type="",
        )
    return device


def interface_ids(device):
    return sorted(Interface.objects.filter(device=device).values_list("id", flat=True))


def post_device_update(client, device, **extra_fields):
    return client.post(
        f"/devices/{device.id}/update/",
        {
            "name": device.name,
            "description": "Updated description",
            "platform": device.platform,
            **extra_fields,
        },
    )


# The device form sends an empty interface_fields value when the interface modal was never applied.
@pytest.mark.django_db
@pytest.mark.parametrize("extra_fields", [{}, {"interface_fields": ""}], ids=["missing", "empty"])
def test_update_device_without_interface_changes_keeps_interfaces(
    authenticated_client, device_with_interfaces, extra_fields
):
    before = interface_ids(device_with_interfaces)

    response = post_device_update(authenticated_client, device_with_interfaces, **extra_fields)

    assert response.status_code == 204
    assert interface_ids(device_with_interfaces) == before


@pytest.mark.django_db
def test_update_device_with_unchanged_interface_draft_keeps_interfaces(authenticated_client, device_with_interfaces):
    before = interface_ids(device_with_interfaces)
    draft = [
        {"id": interface.id, "name": interface.name, "description": "", "type": "", "vrf": ""}
        for interface in Interface.objects.filter(device=device_with_interfaces)
    ]

    response = post_device_update(authenticated_client, device_with_interfaces, interface_fields=json.dumps(draft))

    assert response.status_code == 204
    assert interface_ids(device_with_interfaces) == before


@pytest.mark.django_db
def test_update_device_with_emptied_interface_draft_deletes_interfaces(authenticated_client, device_with_interfaces):
    response = post_device_update(authenticated_client, device_with_interfaces, interface_fields="[]")

    assert response.status_code == 204
    assert interface_ids(device_with_interfaces) == []


# parse_interface_fields


@pytest.mark.parametrize("raw_value", [None, "", "not json", '"a string"', "42"])
def test_parse_interface_fields_returns_empty_list_for_missing_or_invalid_input(raw_value):
    assert parse_interface_fields(raw_value) == []


def test_parse_interface_fields_wraps_single_object_in_list():
    assert parse_interface_fields('{"name": "eth0"}') == [InterfaceFields(name="eth0")]


def test_parse_interface_fields_skips_entries_without_name():
    raw_value = json.dumps([{"name": "  "}, {"description": "no name"}, "not an object", {"name": " eth0 "}])

    assert parse_interface_fields(raw_value) == [InterfaceFields(name="eth0")]


@pytest.mark.parametrize(("raw_id", "expected_id"), [(5, 5), ("5", 5), ("abc", None), ("", None), (None, None)])
def test_parse_interface_fields_converts_id_to_int_where_possible(raw_id, expected_id):
    [interface_field] = parse_interface_fields(json.dumps([{"name": "eth0", "id": raw_id}]))

    assert interface_field.id == expected_id


def test_parse_interface_fields_reads_all_fields_and_uppercase_vrf_key():
    raw_value = json.dumps([{"name": "eth0", "description": "Uplink", "type": "physical", "VRF": "mgmt"}])

    assert parse_interface_fields(raw_value) == [
        InterfaceFields(name="eth0", description="Uplink", type="physical", vrf="mgmt")
    ]


# sync_device_interfaces


@pytest.mark.django_db
def test_sync_device_interfaces_renames_interface_matched_by_id(
    authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    eth1 = Interface.objects.get(device=device_with_interfaces, name="eth1")

    sync_device_interfaces(
        actor=user,
        tenant_id=tenant_id,
        device=device_with_interfaces,
        interface_fields=[InterfaceFields(name="uplink", id=eth0.id), InterfaceFields(name="eth1", id=eth1.id)],
    )

    eth0.refresh_from_db()
    assert eth0.name == "uplink"
    assert interface_ids(device_with_interfaces) == sorted([eth0.id, eth1.id])


@pytest.mark.django_db
def test_sync_device_interfaces_matches_by_name_when_id_is_missing(
    authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    before = interface_ids(device_with_interfaces)

    sync_device_interfaces(
        actor=user,
        tenant_id=tenant_id,
        device=device_with_interfaces,
        interface_fields=[InterfaceFields(name="eth0", description="Re-added"), InterfaceFields(name="eth1")],
    )

    assert interface_ids(device_with_interfaces) == before
    assert Interface.objects.get(device=device_with_interfaces, name="eth0").description == "Re-added"


@pytest.mark.django_db
def test_sync_device_interfaces_creates_new_and_deletes_unlisted_interfaces(
    authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")

    sync_device_interfaces(
        actor=user,
        tenant_id=tenant_id,
        device=device_with_interfaces,
        interface_fields=[InterfaceFields(name="eth0", id=eth0.id), InterfaceFields(name="eth2", vrf="mgmt")],
    )

    interfaces = {interface.name: interface for interface in Interface.objects.filter(device=device_with_interfaces)}
    assert set(interfaces) == {"eth0", "eth2"}
    assert interfaces["eth0"].id == eth0.id
    assert interfaces["eth2"].VRF == "mgmt"


# Interface modal


@pytest.mark.django_db
def test_device_interfaces_modal_loads_saved_interfaces(authenticated_client, device_with_interfaces):
    response = authenticated_client.get(reverse("device-interfaces-modal", args=[device_with_interfaces.id]))

    assert response.status_code == 200
    assert response.context["device_id"] == device_with_interfaces.id
    assert sorted(interface["name"] for interface in response.context["interfaces"]) == ["eth0", "eth1"]
    assert all(interface["id"] is not None for interface in response.context["interfaces"])


@pytest.mark.django_db
def test_device_interfaces_modal_shows_draft_instead_of_saved_interfaces(authenticated_client, device_with_interfaces):
    draft = json.dumps([{"id": None, "name": "draft-only"}])

    response = authenticated_client.get(
        reverse("device-interfaces-modal", args=[device_with_interfaces.id]), {"interface_fields": draft}
    )

    assert response.status_code == 200
    assert [interface["name"] for interface in response.context["interfaces"]] == ["draft-only"]


# An emptied draft must not fall back to the saved interfaces, or deleted rows would reappear in the modal.
@pytest.mark.django_db
def test_device_interfaces_modal_keeps_emptied_draft_empty(authenticated_client, device_with_interfaces):
    response = authenticated_client.get(
        reverse("device-interfaces-modal", args=[device_with_interfaces.id]), {"interface_fields": "[]"}
    )

    assert response.status_code == 200
    assert response.context["interfaces"] == []


@pytest.mark.django_db
def test_device_interfaces_modal_returns_404_for_missing_device(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.get(reverse("device-interfaces-modal", args=[999999]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_new_device_interfaces_modal_starts_empty(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.get(reverse("new-device-interfaces-modal"))

    assert response.status_code == 200
    assert response.context["interfaces"] == []
    assert response.context["device_id"] is None


@pytest.mark.django_db
def test_new_device_interfaces_modal_shows_draft(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.get(
        reverse("new-device-interfaces-modal"), {"interface_fields": json.dumps([{"name": "eth0"}])}
    )

    assert response.status_code == 200
    assert [interface["name"] for interface in response.context["interfaces"]] == ["eth0"]


# Create and delete


@pytest.mark.django_db
def test_create_device_with_interfaces(authenticated_client_with_tenant, create_testing_tenant):
    response = authenticated_client_with_tenant.post(
        reverse("post-device-view"),
        {
            "name": "Test_New_Device",
            "description": "Created from the device form",
            "platform": "juniper",
            "interface_fields": json.dumps([{"id": None, "name": "eth0"}, {"id": None, "name": "eth1", "vrf": "mgmt"}]),
        },
    )

    assert response.status_code == 200
    device = Device.objects.get(name="Test_New_Device", tenant_id=create_testing_tenant.id)
    interfaces = {interface.name: interface for interface in Interface.objects.filter(device=device)}
    assert set(interfaces) == {"eth0", "eth1"}
    assert interfaces["eth1"].VRF == "mgmt"


@pytest.mark.django_db
def test_create_device_with_missing_required_fields_returns_error(authenticated_client_with_tenant):
    device_count = Device.objects.count()

    response = authenticated_client_with_tenant.post(reverse("post-device-view"), {"name": ""})

    assert response.status_code == 400
    assert b"Could not create device" in response.content
    assert Device.objects.count() == device_count


@pytest.mark.django_db
def test_delete_device_removes_device_and_interfaces(authenticated_client, device_with_interfaces):
    device_id = device_with_interfaces.id

    response = authenticated_client.post(reverse("delete-device-view", args=[device_id]))

    assert response.status_code == 204
    assert not Device.objects.filter(id=device_id).exists()
    assert not Interface.objects.filter(device_id=device_id).exists()


@pytest.mark.django_db
def test_delete_missing_device_returns_error(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.post(reverse("delete-device-view", args=[999999]))

    assert response.status_code == 400
    assert b"Could not delete device" in response.content


# Failed saves


# Two rows with the same name make the interface sync fail, which triggers the error re-render.
@pytest.mark.django_db
def test_failed_update_rerenders_modal_with_submitted_data(
    authenticated_client, authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    tag = create_tag(actor=user, tenant_id=tenant_id, name="Test_Tag_Kept", description="")
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    draft = json.dumps([{"id": eth0.id, "name": "eth0"}, {"id": None, "name": "eth0"}])

    response = post_device_update(
        authenticated_client, device_with_interfaces, name="Renamed device", tag_ids=[tag.id], interface_fields=draft
    )

    assert response.status_code == 400
    assert b"Could not update device" in response.content
    object_data = response.context["object_data"]
    assert object_data["id"] == device_with_interfaces.id
    assert object_data["name"] == "Renamed device"
    assert [interface["name"] for interface in object_data["interfaces"]] == ["eth0", "eth0"]
    assert response.context["interface_fields_draft"] == draft
    assert [object_tag.id for object_tag in response.context["object_tags"]] == [tag.id]
    # Manage interfaces must keep pointing at this device, not at the new-device draft modal.
    assert reverse("device-interfaces-modal", args=[device_with_interfaces.id]).encode() in response.content


@pytest.mark.django_db
def test_sync_device_interfaces_clears_vrf(authenticated_user_and_tenant_id, device_with_interfaces):
    user, tenant_id = authenticated_user_and_tenant_id
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    eth0.VRF = "mgmt"
    eth0.save()
    eth1 = Interface.objects.get(device=device_with_interfaces, name="eth1")

    sync_device_interfaces(
        actor=user,
        tenant_id=tenant_id,
        device=device_with_interfaces,
        interface_fields=[InterfaceFields(name="eth0", id=eth0.id, vrf=None), InterfaceFields(name="eth1", id=eth1.id)],
    )

    eth0.refresh_from_db()
    assert not eth0.VRF


# The duplicate interface name makes the save fail after the device fields and tags were already changed.
@pytest.mark.django_db
def test_failed_update_leaves_device_unchanged(
    authenticated_client, authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    tag = create_tag(actor=user, tenant_id=tenant_id, name="Test_Tag_Not_Added", description="")
    interfaces_before = interface_ids(device_with_interfaces)
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    draft = json.dumps([{"id": eth0.id, "name": "eth0"}, {"id": None, "name": "eth0"}])

    response = post_device_update(
        authenticated_client, device_with_interfaces, name="Renamed device", tag_ids=[tag.id], interface_fields=draft
    )

    assert response.status_code == 400
    device = Device.objects.get(id=device_with_interfaces.id)
    assert device.name == "Test_Device_Interfaces"
    assert device.description == "Device used to test interface syncing"
    assert list(device.get_tags()) == []
    assert interface_ids(device_with_interfaces) == interfaces_before


@pytest.mark.django_db
def test_failed_create_leaves_no_device(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.post(
        reverse("post-device-view"),
        {
            "name": "Test_Half_Created_Device",
            "description": "",
            "platform": "juniper",
            "interface_fields": json.dumps([{"name": "eth0"}, {"name": "eth0"}]),
        },
    )

    assert response.status_code == 400
    assert not Device.objects.filter(name="Test_Half_Created_Device").exists()


@pytest.mark.django_db
def test_sync_device_interfaces_reuses_name_of_deleted_interface(
    authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    eth1 = Interface.objects.get(device=device_with_interfaces, name="eth1")

    # eth0 is removed and eth1 is renamed to eth0 in the same save.
    with transaction.atomic():
        sync_device_interfaces(
            actor=user,
            tenant_id=tenant_id,
            device=device_with_interfaces,
            interface_fields=[InterfaceFields(name="eth0", id=eth1.id)],
        )

    assert list(Interface.objects.filter(device=device_with_interfaces).values_list("id", "name")) == [
        (eth1.id, "eth0")
    ]


@pytest.mark.django_db
def test_sync_device_interfaces_swaps_interface_names(authenticated_user_and_tenant_id, device_with_interfaces):
    user, tenant_id = authenticated_user_and_tenant_id
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    eth1 = Interface.objects.get(device=device_with_interfaces, name="eth1")

    with transaction.atomic():
        sync_device_interfaces(
            actor=user,
            tenant_id=tenant_id,
            device=device_with_interfaces,
            interface_fields=[InterfaceFields(name="eth1", id=eth0.id), InterfaceFields(name="eth0", id=eth1.id)],
        )

    eth0.refresh_from_db()
    eth1.refresh_from_db()
    assert (eth0.name, eth1.name) == ("eth1", "eth0")


@pytest.mark.django_db
@pytest.mark.parametrize("raw_value", ["garbage", '"a string"', "42"])
def test_update_device_with_invalid_interface_draft_keeps_interfaces(
    authenticated_client, device_with_interfaces, raw_value
):
    before = interface_ids(device_with_interfaces)

    response = post_device_update(
        authenticated_client, device_with_interfaces, name="Renamed device", interface_fields=raw_value
    )

    assert response.status_code == 400
    assert b"the interface list is invalid" in response.content
    assert interface_ids(device_with_interfaces) == before
    assert Device.objects.get(id=device_with_interfaces.id).name == "Test_Device_Interfaces"
    assert response.context["interface_fields_draft"] == ""


# The new row named eth0 comes first, and the renamed eth0 row claims the saved eth0 by id later on.
@pytest.mark.django_db
def test_sync_device_interfaces_id_match_wins_over_earlier_name_match(
    authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    eth0 = Interface.objects.get(device=device_with_interfaces, name="eth0")
    eth1 = Interface.objects.get(device=device_with_interfaces, name="eth1")

    with transaction.atomic():
        sync_device_interfaces(
            actor=user,
            tenant_id=tenant_id,
            device=device_with_interfaces,
            interface_fields=[
                InterfaceFields(name="eth0"),
                InterfaceFields(name="eth9", id=eth0.id),
                InterfaceFields(name="eth1", id=eth1.id),
            ],
        )

    names_by_id = dict(Interface.objects.filter(device=device_with_interfaces).values_list("id", "name"))
    assert names_by_id[eth0.id] == "eth9"
    assert names_by_id[eth1.id] == "eth1"
    assert sorted(names_by_id.values()) == ["eth0", "eth1", "eth9"]


@pytest.mark.django_db
def test_update_device_with_duplicate_interface_names_gives_clear_error(authenticated_client, device_with_interfaces):
    before = interface_ids(device_with_interfaces)
    draft = json.dumps([{"name": "eth0"}, {"name": "eth1"}, {"name": "eth0"}])

    response = post_device_update(authenticated_client, device_with_interfaces, interface_fields=draft)

    assert response.status_code == 400
    assert b"Interface names must be unique. Used more than once: eth0." in response.content
    assert interface_ids(device_with_interfaces) == before


# Unique device names


def post_device_create(client, name):
    return client.post(
        reverse("post-device-view"),
        {"name": name, "description": "", "platform": "juniper"},
    )


@pytest.mark.django_db
def test_create_device_with_name_taken_in_same_tenant_is_refused(
    authenticated_client, device_with_interfaces, create_testing_tenant
):
    response = post_device_create(authenticated_client, device_with_interfaces.name)

    assert response.status_code == 400
    assert b"Could not create device: A device with this name already exists." in response.content
    assert b"__all__" not in response.content
    assert Device.objects.filter(tenant=create_testing_tenant, name=device_with_interfaces.name).count() == 1


@pytest.mark.django_db
def test_device_name_can_be_reused_in_another_tenant(authenticated_user_and_tenant_id, device_with_interfaces):
    user, _ = authenticated_user_and_tenant_id
    other_tenant = Tenant.objects.create(tenant_name="Other Test Tenant")
    TenantUserMember.objects.create(user=user, tenant=other_tenant, role=TenantUserMember.TenantRole.ADMIN)

    device = create_device(
        actor=user,
        tenant_id=other_tenant.id,
        name=device_with_interfaces.name,
        platform="juniper",
        description="",
    )

    assert device.name == device_with_interfaces.name


@pytest.mark.django_db
def test_rename_device_to_name_taken_in_same_tenant_is_refused(
    authenticated_client, authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    other_device = create_device(
        actor=user, tenant_id=tenant_id, name="Test_Other_Device", platform="juniper", description=""
    )

    response = post_device_update(authenticated_client, other_device, name=device_with_interfaces.name)

    assert response.status_code == 400
    assert b"Could not update device: A device with this name already exists." in response.content
    assert b"__all__" not in response.content
    other_device.refresh_from_db()
    assert other_device.name == "Test_Other_Device"


# Validation errors are shown as "Field: message" instead of the raw {'field': [...]} dict.
@pytest.mark.django_db
def test_create_device_with_blank_fields_names_each_field(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.post(reverse("post-device-view"), {"name": ""})

    assert response.status_code == 400
    assert b"Name: This field cannot be blank." in response.content
    assert b"Platform: This field cannot be blank." in response.content
    assert b"&#x27;name&#x27;" not in response.content


@pytest.mark.django_db
def test_too_long_interface_name_says_it_is_the_interface_name(authenticated_client, device_with_interfaces):
    response = post_device_update(
        authenticated_client,
        device_with_interfaces,
        interface_fields=json.dumps([{"name": "x" * 256}]),
    )

    assert response.status_code == 400
    assert b"Interface name: Ensure this value has at most 255 characters (it has 256)." in response.content
    assert b"&#x27;name&#x27;" not in response.content


# Migrates back to before the unique device name constraint, creates duplicates, and migrates forward again.
# Runs inside the test transaction, so PostgreSQL rolls the schema changes back afterwards.
@pytest.mark.django_db
def test_migration_renames_existing_duplicate_device_names():
    before_constraint = [("objects", "0007_defer_unique_interface_name")]
    executor = MigrationExecutor(connection)
    executor.migrate(before_constraint)
    old_apps = executor.loader.project_state(before_constraint).apps
    OldTenant = old_apps.get_model("objects", "Tenant")
    OldDevice = old_apps.get_model("objects", "Device")

    tenant = OldTenant.objects.create(tenant_name="Migration Test Tenant")
    other_tenant = OldTenant.objects.create(tenant_name="Migration Test Tenant 2")
    devices = [
        OldDevice.objects.create(tenant=tenant, name="testing", platform="juniper", type="t"),
        OldDevice.objects.create(tenant=tenant, name="testing", platform="juniper", type="t"),
        OldDevice.objects.create(tenant=tenant, name="testing (2)", platform="juniper", type="t"),
        OldDevice.objects.create(tenant=tenant, name="testing", platform="juniper", type="t"),
        OldDevice.objects.create(tenant=other_tenant, name="testing", platform="juniper", type="t"),
    ]

    # The inserts above leave deferred foreign key checks pending in the test transaction, and PostgreSQL refuses
    # to ALTER a table with pending checks. Running them now lets the migration add the constraint.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())

    names = dict(Device.objects.filter(id__in=[device.id for device in devices]).values_list("id", "name"))
    # The oldest keeps its name, and "testing (2)" was already taken, so the next duplicate gets "testing (3)".
    assert [names[device.id] for device in devices] == [
        "testing",
        "testing (3)",
        "testing (2)",
        "testing (4)",
        "testing",
    ]


@pytest.mark.django_db
def test_interface_page_renders_shared_draft_buttons(authenticated_client, device_with_interfaces):
    interface = Interface.objects.filter(device=device_with_interfaces).order_by("id").first()

    response = authenticated_client.get(reverse("interface-view", kwargs={"interface_id": interface.id}))

    content = response.content.decode()
    assert response.status_code == 200
    assert "draft-save-btn" in content
    assert "toggleDifferences(this)" in content
    assert "saveDraftChanges(this)" in content
    assert 'data-draft-table="interfaces-table"' in content
    assert (
        f'data-save-url="{reverse("save-interface-filter-draft-view", kwargs={"interface_id": interface.id})}"'
        in content
    )


# Reads the options of each <select> by id, as {select_id: [option attributes, with the option text as "text"]}.
class SelectOptionsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.options = {}
        self.select_id = None
        self.option = None

    def handle_starttag(self, tag, attrs):
        if tag == "select":
            self.select_id = dict(attrs).get("id")
            self.options[self.select_id] = []
        elif tag == "option" and self.select_id is not None:
            self.option = {**dict(attrs), "text": ""}
            self.options[self.select_id].append(self.option)

    def handle_data(self, data):
        if self.option is not None:
            self.option["text"] += data.strip()

    def handle_endtag(self, tag):
        if tag == "option":
            self.option = None
        elif tag == "select":
            self.select_id = None


def select_options(content):
    parser = SelectOptionsParser()
    parser.feed(content.decode())
    return parser.options


# The device form picks a vendor first, and only the chosen vendor's platforms can be submitted.
@pytest.mark.django_db
def test_add_device_form_lists_vendors(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.get(reverse("modal-add-form-content", args=["devices", "item"]))

    assert response.status_code == 200
    vendors = select_options(response.content)["platform-vendor"]
    assert [vendor["text"] for vendor in vendors][:4] == ["Select platform", "Arista", "Aruba", "Brocade"]
    assert "Juniper" in [vendor["value"] for vendor in vendors]
    assert not any("selected" in vendor for vendor in vendors)

    # No vendor is chosen yet, so no platform can be submitted and the platform dropdown is hidden.
    platforms = select_options(response.content)["platform"]
    assert all("disabled" in platform for platform in platforms)
    assert b'<div class="form-group" hidden>' in response.content


@pytest.mark.django_db
def test_update_device_form_preselects_vendor_and_platform(authenticated_client, device_with_interfaces):
    device_with_interfaces.platform = "srx"
    device_with_interfaces.save()

    response = authenticated_client.get(reverse("modal-update", args=[f"device-{device_with_interfaces.id}"]))

    assert response.status_code == 200
    options = select_options(response.content)
    assert [vendor["value"] for vendor in options["platform-vendor"] if "selected" in vendor] == ["Juniper"]
    assert [platform["value"] for platform in options["platform"] if "selected" in platform] == ["srx"]
    # Only Juniper's platforms can be chosen, and since there are several, the platform dropdown is shown.
    assert [platform["text"] for platform in options["platform"] if "disabled" not in platform] == [
        "Juniper",
        "Juniper EVO",
        "Juniper MSMPC",
        "Juniper SRX",
        "Juniper SRX Loopback",
    ]
    assert b'<div class="form-group" hidden>' not in response.content


# The devices table shows the platform's label instead of the stored key.
@pytest.mark.django_db
def test_devices_page_shows_platform_label(authenticated_client, device_with_interfaces):
    device_with_interfaces.platform = "srx"
    device_with_interfaces.save()

    response = authenticated_client.get(reverse("devices"))

    assert response.status_code == 200
    assert "Juniper SRX" in response.content.decode()


@pytest.mark.django_db
def test_update_device_form_hides_platform_for_single_platform_vendor(authenticated_client, device_with_interfaces):
    device_with_interfaces.platform = "fortigate"
    device_with_interfaces.save()

    response = authenticated_client.get(reverse("modal-update", args=[f"device-{device_with_interfaces.id}"]))

    options = select_options(response.content)
    assert [vendor["value"] for vendor in options["platform-vendor"] if "selected" in vendor] == ["Fortinet"]
    assert [platform["value"] for platform in options["platform"] if "selected" in platform] == ["fortigate"]
    assert b'<div class="form-group" hidden>' in response.content


# Devices have no free-text type. The first column says what kind of row it is, and its header is empty.
@pytest.mark.django_db
def test_devices_page_first_column_shows_device_and_group(
    authenticated_client, authenticated_user_and_tenant_id, device_with_interfaces
):
    user, tenant_id = authenticated_user_and_tenant_id
    group = create_device_group(actor=user, tenant_id=tenant_id, name="Test_Device_Group", description="")

    response = authenticated_client.get(reverse("devices"))

    assert response.status_code == 200
    devices = response.context["devices"]
    assert devices["headers"] == ["", "Name", "Description", "Platform", "Tags", ""]
    first_cells = {row["id"]: row["cells"][0] for row in devices["rows"]}
    assert first_cells[f"device-{device_with_interfaces.id}"] == "Device"
    assert first_cells[f"devicegroup-{group.id}"] == "Group"
    # The first column is still shown, just without a header text.
    assert b'<th class="col-1"></th>' in response.content


@pytest.mark.django_db
def test_created_device_row_shows_device_in_first_column(authenticated_client_with_tenant):
    response = post_device_create(authenticated_client_with_tenant, "Test_New_Row_Device")

    assert response.status_code == 200
    assert response.context["row"]["cells"][0] == "Device"
    assert response.context["headers"] == ["", "Name", "Description", "Platform", "Tags", ""]


@pytest.mark.django_db
def test_device_form_has_no_type_input(authenticated_client_with_tenant):
    response = authenticated_client_with_tenant.get(reverse("modal-add-form-content", args=["devices", "item"]))

    assert response.status_code == 200
    assert b'name="type"' not in response.content
    assert b"e.g. firewall, router, switch" not in response.content


# The first select picks the platform (e.g. Juniper), and the second its type (e.g. Juniper SRX).
@pytest.mark.django_db
def test_device_form_labels_read_platform_and_type(authenticated_client, device_with_interfaces):
    response = authenticated_client.get(reverse("modal-update", args=[f"device-{device_with_interfaces.id}"]))

    content = response.content.decode()
    assert response.status_code == 200
    assert '<label for="platform-vendor">Platform<span class="required"> *</span></label>' in content
    assert '<label for="platform">Type<span class="required"> *</span></label>' in content
    assert ">Vendor<" not in content
    assert select_options(response.content)["platform-vendor"][0]["text"] == "Select platform"


@pytest.mark.django_db
def test_create_device_without_type(authenticated_client_with_tenant, create_testing_tenant):
    response = authenticated_client_with_tenant.post(
        reverse("post-device-view"),
        {"name": "Test_Typeless_Device", "description": "", "platform": "srx"},
    )

    assert response.status_code == 200
    device = Device.objects.get(name="Test_Typeless_Device", tenant_id=create_testing_tenant.id)
    assert device.platform == "srx"


@pytest.mark.django_db
def test_update_device_without_type(authenticated_client, device_with_interfaces):
    response = authenticated_client.post(
        f"/devices/{device_with_interfaces.id}/update/",
        {"name": "Renamed_Typeless_Device", "description": "", "platform": "srx"},
    )

    assert response.status_code == 204
    device_with_interfaces.refresh_from_db()
    assert device_with_interfaces.name == "Renamed_Typeless_Device"
    assert device_with_interfaces.platform == "srx"
