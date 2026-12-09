import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.services.attribute_objects.create_attribute_objects import create_tag
from backend.services.config_generation.generate_interface_config import generate_interface_config_results
from backend.services.delete import delete_device, delete_interface
from backend.services.draft import DraftError
from backend.services.filter_objects.create_filter_objects import create_filter
from backend.services.get import (
    get_all_devices_from_tenant,
    get_all_devices_with_tags_from_tenant,
    get_all_filters_from_interface,
    get_all_filters_from_tenant,
    get_all_interfaces_from_device,
    get_all_interfaces_from_tenant,
    get_all_objects_with_certain_tag,
    get_object_by_type_and_id,
)
from backend.services.interface_filter_draft import (
    apply_all_interface_filter_drafts,
    get_tenant_interface,
    stage_interface_filter_selection,
)
from backend.services.membership import add_filter_to_interface, add_tag_to_object
from backend.services.tenant_objects.create_tenant_objects import create_device, create_interface
from backend.services.update import update_device, update_filter, update_interface
from constants import GLOBAL_TENANT_ID

pytestmark = pytest.mark.django_db


@pytest.fixture
def visibility(superuser, create_testing_tenant):
    tenant = Tenant.objects.create(tenant_name="Device visibility tenant")
    admin = get_user_model().objects.create_user(username="device-visibility-admin")
    TenantUserMember.objects.create(user=admin, tenant=tenant, role=TenantUserMember.TenantRole.ADMIN)
    global_device = create_device(
        actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="global-visibility-device", platform="juniper", description=""
    )
    global_interface = create_interface(
        actor=superuser,
        tenant_id=GLOBAL_TENANT_ID,
        name="global-visibility-iface",
        description="",
        device_id=global_device.id,
        type="",
    )
    own_device = create_device(
        actor=superuser, tenant_id=tenant.id, name="own-visibility-device", platform="juniper", description=""
    )
    own_interface = create_interface(
        actor=superuser,
        tenant_id=tenant.id,
        name="own-visibility-iface",
        description="",
        device_id=own_device.id,
        type="",
    )
    return tenant, admin, global_device, global_interface, own_device, own_interface


def test_global_devices_and_interfaces_are_hidden_from_tenant_admin(visibility):
    tenant, admin, global_device, global_interface, own_device, own_interface = visibility
    assert list(get_all_devices_from_tenant(admin, tenant.id)) == [own_device]
    assert list(get_all_interfaces_from_tenant(admin, tenant.id)) == [own_interface]
    _, devices = get_all_devices_with_tags_from_tenant(admin, tenant.id)
    assert list(devices) == [own_device]
    for kind, obj in (("device", global_device), ("interface", global_interface)):
        with pytest.raises(PermissionDenied):
            get_object_by_type_and_id(admin, tenant.id, kind, obj.id)
    with pytest.raises(PermissionDenied):
        get_all_interfaces_from_device(admin, tenant.id, global_device.id)
    with pytest.raises(PermissionDenied):
        get_all_filters_from_interface(admin, tenant.id, global_interface.id)
    with pytest.raises(DraftError, match="Interface not found"):
        get_tenant_interface(admin, tenant.id, global_interface.id)
    result = generate_interface_config_results(actor=admin, tenant_id=tenant.id, interface_id=global_interface.id)
    assert result.has_errors


def test_superuser_can_access_and_edit_global_device_in_another_tenant(superuser, visibility):
    tenant, _, device, interface, _, _ = visibility
    assert device in get_all_devices_from_tenant(superuser, tenant.id)
    assert interface in get_all_interfaces_from_tenant(superuser, tenant.id)
    assert get_object_by_type_and_id(superuser, tenant.id, "device", device.id) == device
    assert get_tenant_interface(superuser, tenant.id, interface.id) == interface
    update_device(actor=superuser, tenant_id=tenant.id, device_id=device.id, description="changed")
    update_interface(actor=superuser, tenant_id=tenant.id, interface_id=interface.id, description="changed")
    device.refresh_from_db()
    interface.refresh_from_db()
    assert device.description == interface.description == "changed"


def test_superuser_can_create_and_delete_interfaces_on_another_tenants_device(superuser, visibility):
    tenant, admin, device, interface, _, _ = visibility
    with pytest.raises(ValueError):
        create_interface(
            actor=admin, tenant_id=tenant.id, name="denied", description="", device_id=device.id, type=""
        )
    with pytest.raises(ValueError):
        delete_interface(admin, tenant.id, interface.id)
    with pytest.raises(ValueError):
        delete_device(admin, tenant.id, device.id)
    new_interface = create_interface(
        actor=superuser, tenant_id=tenant.id, name="allowed", description="", device_id=device.id, type=""
    )
    delete_interface(superuser, tenant.id, new_interface.id)
    delete_device(superuser, tenant.id, device.id)
    assert not type(device).objects.filter(id=device.id).exists()


def test_global_filter_can_be_added_to_own_device_but_not_to_global_device_by_admin(superuser, visibility):
    tenant, admin, _, global_interface, _, own_interface = visibility
    global_filter = create_filter(
        actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="visibility-global-filter", description=""
    )
    add_filter_to_interface(
        actor=admin,
        tenant_id=tenant.id,
        filter_id=global_filter.id,
        interface_id=own_interface.id,
        policy_sequence=1,
        enable=True,
        direction="in",
    )
    assert FilterInterface.objects.filter(interface=own_interface, filter=global_filter).exists()
    with pytest.raises(PermissionDenied):
        add_filter_to_interface(
            actor=admin,
            tenant_id=tenant.id,
            filter_id=global_filter.id,
            interface_id=global_interface.id,
            policy_sequence=1,
            enable=True,
            direction="in",
        )


def test_global_member_can_read_filters_but_cannot_modify_them_or_access_devices(superuser, visibility):
    tenant, admin, device, interface, _, _ = visibility
    global_filter = create_filter(
        actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="global-member-filter", description=""
    )
    TenantUserMember.objects.create(user=admin, tenant_id=GLOBAL_TENANT_ID, role=TenantUserMember.TenantRole.ADMIN)
    assert global_filter in get_all_filters_from_tenant(admin, tenant.id)
    assert global_filter in get_all_filters_from_tenant(admin, GLOBAL_TENANT_ID)
    assert not get_all_devices_from_tenant(admin, GLOBAL_TENANT_ID).exists()
    assert not get_all_interfaces_from_tenant(admin, GLOBAL_TENANT_ID).exists()
    with pytest.raises(PermissionDenied):
        update_filter(actor=admin, tenant_id=GLOBAL_TENANT_ID, filter_id=global_filter.id, name="changed")
    with pytest.raises(PermissionDenied):
        get_object_by_type_and_id(admin, GLOBAL_TENANT_ID, "device", device.id)
    with pytest.raises(DraftError, match="Interface not found"):
        get_tenant_interface(admin, GLOBAL_TENANT_ID, interface.id)


def test_superuser_cross_tenant_draft_uses_device_owner_filter_scope(superuser, visibility):
    tenant, _, _, interface, _, _ = visibility
    global_filter = create_filter(
        actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="visibility-draft-global", description=""
    )
    local_filter = create_filter(actor=superuser, tenant_id=tenant.id, name="visibility-draft-local", description="")
    args = {"actor": superuser, "tenant_id": tenant.id, "interface_id": interface.id}
    with pytest.raises(DraftError, match="Invalid filter selection"):
        stage_interface_filter_selection(**args, direction="in", selection=[(local_filter.id, True)], moved_ids=[])
    stage_interface_filter_selection(**args, direction="in", selection=[(global_filter.id, True)], moved_ids=[])
    apply_all_interface_filter_drafts(actor=superuser, tenant_id=tenant.id)
    assert FilterInterface.objects.filter(interface=interface, filter=global_filter).exists()


def test_superuser_cross_tenant_draft_can_use_device_owners_filters(superuser, visibility):
    tenant, _, _, _, _, _ = visibility
    other_tenant = Tenant.objects.create(tenant_name="Other device owner")
    other_device = create_device(
        actor=superuser, tenant_id=other_tenant.id, name="other-device", platform="juniper", description=""
    )
    other_interface = create_interface(
        actor=superuser,
        tenant_id=other_tenant.id,
        name="other-interface",
        description="",
        device_id=other_device.id,
        type="",
    )
    owner_filter = create_filter(actor=superuser, tenant_id=other_tenant.id, name="owner-filter", description="")
    selected_filter = create_filter(actor=superuser, tenant_id=tenant.id, name="selected-filter", description="")
    args = {"actor": superuser, "tenant_id": tenant.id, "interface_id": other_interface.id}
    with pytest.raises(DraftError, match="Invalid filter selection"):
        stage_interface_filter_selection(**args, direction="in", selection=[(selected_filter.id, True)], moved_ids=[])
    stage_interface_filter_selection(**args, direction="in", selection=[(owner_filter.id, True)], moved_ids=[])
    apply_all_interface_filter_drafts(actor=superuser, tenant_id=tenant.id)
    assert FilterInterface.objects.filter(interface=other_interface, filter=owner_filter).exists()


def test_global_device_and_interface_are_not_exposed_through_tags(superuser, visibility):
    tenant, admin, device, interface, _, _ = visibility
    tag = create_tag(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="global-device-tag", description="")
    for obj in (device, interface):
        add_tag_to_object(actor=superuser, tenant_id=GLOBAL_TENANT_ID, tag=tag, obj=obj)
    _, objects = get_all_objects_with_certain_tag(admin, tenant.id, tag.id)
    assert device not in objects["device"]
    assert interface not in objects["interface"]
    with pytest.raises(PermissionDenied):
        add_tag_to_object(actor=admin, tenant_id=tenant.id, tag=tag, obj=device)


def test_interface_page_denies_admin_but_allows_superuser(superuser, visibility):
    tenant, admin, _, interface, _, _ = visibility
    client = Client()
    url = reverse("interface-view", kwargs={"interface_id": interface.id})
    client.force_login(admin)
    assert client.get(f"/api/set_tenant?tenant_id={tenant.id}").status_code == 200
    assert client.get(url).status_code == 404
    assert client.get("/api/get_interfaces_for_device", {"device_id": interface.device_id}).status_code == 403
    client.force_login(superuser)
    assert client.get(f"/api/set_tenant?tenant_id={tenant.id}").status_code == 200
    assert client.get(url).status_code == 200
