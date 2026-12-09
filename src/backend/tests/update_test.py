import inspect
import ipaddress

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from backend.objects.filters.rule import Rule
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.interface_direction import InterfaceDirection
from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.services.filter_objects.create_filter_objects import create_filter
from backend.services.membership import add_filter_to_interface
from backend.services.tenant_objects.create_tenant_objects import create_device, create_interface
from backend.services.update import (
    update_address,
    update_address_group,
    update_device,
    update_device_group,
    update_filter,
    update_filter_interface,
    update_interface,
    update_rule,
    update_service,
    update_service_group,
    update_tag,
)
from constants import GLOBAL_TENANT_ID


def convert_ipv4_to_ipv6(ipv4_network):
    if ipv4_network is None:
        return None

    value = str(ipv4_network).strip()

    if "/" in value:
        net = ipaddress.IPv4Network(value, strict=False)
        ipv6_addr = ipaddress.IPv6Address(f"::ffff:{net.network_address}")
        return ipaddress.IPv6Network((ipv6_addr, 96 + net.prefixlen), strict=False)

    addr = ipaddress.IPv4Address(value)
    ipv6_addr = ipaddress.IPv6Address(f"::ffff:{addr}")
    return ipaddress.IPv6Network((ipv6_addr, 128), strict=False)


@pytest.mark.django_db
class TestUpdate:
    def test_update_address(self, request_with_session, sample_addresses):
        for address in sample_addresses:
            new_name = f"{address.name}_updated"

            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                name=new_name,
                description="updated address description",
            )

            address.refresh_from_db()
            assert address.name == new_name
            assert address.description == "updated address description"

            if address.ipv4_type == "standard" and not address.ipv6_type and address.ipv4Network:
                old_ipv4_network = address.ipv4Network

                update_address(
                    actor=request_with_session.user,
                    tenant_id=request_with_session.tenant_id,
                    address_id=address.id,
                    ipv6_type="standard",
                    ipv6Network=convert_ipv4_to_ipv6(old_ipv4_network),
                )

                address.refresh_from_db()
                assert address.ipv6_type == "standard"
                assert str(address.ipv6Network) == str(convert_ipv4_to_ipv6(old_ipv4_network))

    def test_update_address_with_ipv4_auto_host(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.10.5",
        )

        address.refresh_from_db()
        assert address.addr_type == "host"
        assert address.ipv4_type == "standard"
        assert str(address.get_address()[0][0]) == "192.168.10.5/32"

    def test_update_address_with_ipv4_auto_network(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.20.0/24",
        )

        address.refresh_from_db()
        assert address.addr_type == "network"
        assert address.ipv4_type == "standard"
        assert str(address.get_address()[0][0]) == "192.168.20.0/24"

    def test_update_address_with_ipv4_auto_range(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.30.10-192.168.30.20",
        )

        address.refresh_from_db()
        assert address.addr_type == "range"
        assert address.ipv4_type == "custom_range"

        ipv4_networks, _ = address.get_address()
        assert str(ipv4_networks[0]) == "192.168.30.10/31"
        assert str(ipv4_networks[-1]) == "192.168.30.20/32"

    def test_update_address_with_ipv6_auto_host(self, request_with_session, sample_addresses):
        address = sample_addresses[2]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv6_auto="2001:db8::10",
        )

        address.refresh_from_db()
        assert address.addr_type == "host"
        assert address.ipv6_type == "standard"
        assert str(address.get_address()[1][0]) == "2001:db8::10/128"

    def test_update_address_with_ipv6_auto_network(self, request_with_session, sample_addresses):
        address = sample_addresses[2]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv6_auto="2001:db8:20::/64",
        )

        address.refresh_from_db()
        assert address.addr_type == "network"
        assert address.ipv6_type == "standard"
        assert str(address.get_address()[1][0]) == "2001:db8:20::/64"

    def test_update_address_with_ipv6_auto_range(self, request_with_session, sample_addresses):
        address = sample_addresses[2]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.30.10-192.168.30.20",
            ipv6_auto="2001:db8:30::10-2001:db8:30::20",
        )

        address.refresh_from_db()
        assert address.addr_type == "range"
        assert address.ipv6_type == "custom_range"

        _, ipv6_networks = address.get_address()
        assert str(ipv6_networks[0]) == "2001:db8:30::10/124"
        assert str(ipv6_networks[-1]) == "2001:db8:30::20/128"

    def test_update_address_with_matching_ipv4_ipv6_auto_range(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.60.10-192.168.60.20",
            ipv6_auto="2001:db8:60::10-2001:db8:60::20",
        )

        address.refresh_from_db()
        assert address.addr_type == "range"
        assert address.ipv4_type == "custom_range"
        assert address.ipv6_type == "custom_range"

    def test_update_address_allows_ipv4_range_and_ipv6_network(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        update_address(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            address_id=address.id,
            ipv4_auto="192.168.65.10-192.168.65.20",
            ipv6_auto="2001:db8:65::/64",
        )

        address.refresh_from_db()
        assert address.addr_type == "range"
        assert address.ipv4_type == "custom_range"
        assert address.ipv6_type == "standard"

    def test_update_address_rejects_mixed_ipv4_host_and_ipv6_range(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(TypeError, match="Address type mismatch"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv4_auto="192.168.70.10",
                ipv6_auto="2001:db8:70::10-2001:db8:70::20",
            )

    def test_update_address_rejects_mixed_ipv4_range_and_ipv6_host(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(TypeError, match="Address type mismatch"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv4_auto="192.168.80.10-192.168.80.20",
                ipv6_auto="2001:db8::80",
            )

    def test_update_address_rejects_invalid_ipv4_range_with_cidr(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(ValueError, match="Invalid IPv4 range format"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv4_auto="192.168.90.0/24-192.168.90.20",
            )

    def test_update_address_rejects_invalid_ipv6_range_with_cidr(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(ValueError, match="Invalid IPv6 range format"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv6_auto="2001:db8:90::/64-2001:db8:90::20",
            )

    def test_update_address_rejects_mixed_ipv4_host_and_ipv6_network(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(TypeError, match="Address type mismatch"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv4_auto="192.168.100.10",
                ipv6_auto="2001:db8:100::/64",
            )

    def test_update_address_rejects_mixed_ipv4_network_and_ipv6_host(self, request_with_session, sample_addresses):
        address = sample_addresses[0]

        with pytest.raises(TypeError, match="Address type mismatch"):
            update_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address.id,
                ipv4_auto="192.168.110.0/24",
                ipv6_auto="2001:db8::110",
            )

    def test_update_service(self, request_with_session, sample_services):
        for service in sample_services:
            new_name = f"{service.name}_updated"

            update_service(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                service_id=service.id,
                name=new_name,
                description="updated service description",
                port_start=1000,
                port_end=2000,
            )

            service.refresh_from_db()
            assert service.name == new_name
            assert service.description == "updated service description"
            assert service.port_start == 1000
            assert service.port_end == 2000

    def test_update_address_group(self, request_with_session, sample_address_group):
        for address_group in sample_address_group:
            new_name = f"{address_group.name}_updated"

            update_address_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_group_id=address_group.id,
                name=new_name,
                description="updated address group description",
            )

            address_group.refresh_from_db()
            assert address_group.name == new_name
            assert address_group.description == "updated address group description"

    def test_update_address_group_invalid_type(self, request_with_session, sample_address_group):
        address_group = sample_address_group[0]
        old_name = address_group.name

        with pytest.raises(ValueError, match="Address group type must be 'group'"):
            update_address_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_group_id=address_group.id,
                addr_type="standard",
            )

        address_group.refresh_from_db()
        assert address_group.name == old_name

    def test_update_service_group(self, request_with_session, sample_service_group):
        service_group = sample_service_group
        new_name = f"{service_group.name}_updated"

        update_service_group(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            service_group_id=service_group.id,
            name=new_name,
            description="updated service group description",
        )

        service_group.refresh_from_db()
        assert service_group.name == new_name
        assert service_group.description == "updated service group description"

    def test_update_service_group_invalid_type(self, request_with_session, sample_service_group):
        service_group = sample_service_group

        with pytest.raises(ValueError, match="Service group type must be 'group'"):
            update_service_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                service_group_id=service_group.id,
                service_type="tcp",
            )

    def test_update_device(self, request_with_session, sample_devices):
        for device in sample_devices:
            new_name = f"{device.name}_updated"

            update_device(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                device_id=device.id,
                name=new_name,
                description="updated device description",
                platform="cisco",
            )

            device.refresh_from_db()
            assert device.name == new_name
            assert device.description == "updated device description"
            assert device.platform == "cisco"

    # Devices have no type field, so update_device takes no type and updates the other fields on their own.
    def test_update_device_without_type(self, request_with_session, sample_devices):
        device = sample_devices[0]

        update_device(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            device_id=device.id,
            name="Typeless_Device",
            description="no type",
            platform="srx",
        )

        device.refresh_from_db()
        assert (device.name, device.description, device.platform) == ("Typeless_Device", "no type", "srx")
        assert "type" not in inspect.signature(update_device).parameters

    def test_update_device_normalizes_platform(self, request_with_session, sample_devices):
        device = sample_devices[0]

        update_device(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            device_id=device.id,
            platform="CISCO",
        )

        device.refresh_from_db()
        assert device.platform == "cisco"

    def test_update_device_with_invalid_platform_is_refused(self, request_with_session, sample_devices):
        device = sample_devices[0]

        with pytest.raises(ValueError, match="Platform: Value 'fortinet' is not a valid choice."):
            update_device(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                device_id=device.id,
                platform="fortinet",
            )

        device.refresh_from_db()
        assert device.platform == "juniper"

    def test_update_device_group(self, request_with_session, sample_device_groups):
        for device_group in sample_device_groups:
            new_name = f"{device_group.name}_updated"

            update_device_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                device_group_id=device_group.id,
                name=new_name,
                description="updated device group description",
            )

            device_group.refresh_from_db()
            assert device_group.name == new_name
            assert device_group.description == "updated device group description"

    def test_update_tag(self, request_with_session, sample_tags):
        for tag in sample_tags:
            new_name = f"{tag.name}_updated"

            update_tag(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                tag_id=tag.id,
                name=new_name,
                description="updated tag description",
                color="#123456",
            )

            tag.refresh_from_db()
            assert tag.name == new_name
            assert tag.description == "updated tag description"
            assert tag.color == "#123456"

    def test_update_interface(self, request_with_session, sample_interfaces):
        for interface in sample_interfaces:
            new_name = f"{interface.name}_updated"

            update_interface(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                interface_id=interface.id,
                name=new_name,
                description="updated interface description",
                type="layer3",
                VRF="updated-vrf",
            )

            interface.refresh_from_db()
            assert interface.name == new_name
            assert interface.description == "updated interface description"
            assert interface.type == "layer3"
            assert interface.VRF == "updated-vrf"

    def test_update_filter(self, request_with_session, sample_filters):
        for filter_obj in sample_filters:
            new_name = f"{filter_obj.name}_updated"

            update_filter(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                filter_id=filter_obj.id,
                name=new_name,
                description="updated filter description",
            )

            filter_obj.refresh_from_db()
            assert filter_obj.name == new_name
            assert filter_obj.description == "updated filter description"

    def test_update_rule(self, request_with_session, sample_rules):
        for rule in sample_rules:
            new_name = f"{rule.name}_updated"

            update_rule(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                rule_id=rule.id,
                name=new_name,
                description="updated rule description",
                action="deny",
                log_type="start",
                hit_count=123,
                rule_sequence=rule.rule_sequence,
            )

            rule.refresh_from_db()
            assert rule.name == new_name
            assert rule.description == "updated rule description"
            assert rule.action == "deny"
            assert rule.log_type == "start"
            assert rule.hit_count == 123
            assert rule.rule_sequence == rule.rule_sequence

    def test_update_rule_moves_rule_between_filters_and_reorders_sequences(
        self,
        request_with_session,
        sample_rules,
    ):
        original_rule = sample_rules[0]
        original_filter_id = original_rule.filter.id
        target_filter = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Target_Filter_For_Move",
            description="Target filter for move sequence test",
        )

        update_rule(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            rule_id=original_rule.id,
            filter=target_filter,
            rule_sequence=1,
        )

        original_rule.refresh_from_db()
        assert original_rule.filter_id == target_filter.id
        assert original_rule.rule_sequence == 1

        remaining_rules = list(Rule.objects.filter(filter_id=original_filter_id).order_by("rule_sequence"))
        assert [rule.rule_sequence for rule in remaining_rules] == [1]

    def test_update_rule_can_not_move_rule_to_a_filter_owned_by_another_tenant(
        self, superuser, request_with_session, sample_rules
    ):
        rule = sample_rules[0]
        other_filter = create_filter(
            actor=superuser,
            tenant_id=GLOBAL_TENANT_ID,
            name="Global_Rule_Filter",
            description="",
        )

        with pytest.raises(ValueError, match="same tenant as its filter"):
            update_rule(
                actor=superuser,
                tenant_id=request_with_session.tenant_id,
                rule_id=rule.id,
                filter=other_filter,
                rule_sequence=1,
            )

        rule.refresh_from_db()
        assert rule.filter_id != other_filter.id

    def test_superuser_can_attach_filter_to_interface(self, request_with_session, sample_interfaces):
        interface = sample_interfaces[0]
        filter_obj = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Superuser_Interface_Filter",
            description="Superuser can attach filters to interfaces",
        )

        interface_result, filter_result = add_filter_to_interface(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            filter_id=filter_obj.id,
            interface_id=interface.id,
            policy_sequence=1,
            enable=True,
            direction="in",
        )

        assert interface_result.id == interface.id
        assert filter_result.id == filter_obj.id

    def test_filter_interface_policy_sequence_reindexes(self, request_with_session, sample_interfaces):
        interface = sample_interfaces[0]
        interface_direction = InterfaceDirection.objects.get(interface=interface, direction="in")
        first_filter = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Interface_Filter_1",
            description="First filter for policy sequence test",
        )
        second_filter = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Interface_Filter_2",
            description="Second filter for policy sequence test",
        )
        third_filter = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Interface_Filter_3",
            description="Third filter for policy sequence test",
        )

        add_filter_to_interface(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            filter_id=first_filter.id,
            interface_id=interface.id,
            policy_sequence=1,
            enable=True,
            direction="in",
        )
        add_filter_to_interface(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            filter_id=second_filter.id,
            interface_id=interface.id,
            policy_sequence=2,
            enable=True,
            direction="in",
        )
        add_filter_to_interface(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            filter_id=third_filter.id,
            interface_id=interface.id,
            policy_sequence=2,
            enable=True,
            direction="in",
        )

        first_link = FilterInterface.objects.get(filter=first_filter, interface_direction=interface_direction)
        second_link = FilterInterface.objects.get(filter=second_filter, interface_direction=interface_direction)
        third_link = FilterInterface.objects.get(filter=third_filter, interface_direction=interface_direction)

        assert first_link.policy_sequence == 1
        assert second_link.policy_sequence == 3
        assert third_link.policy_sequence == 2

        out_of_range_filter = create_filter(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            name="Interface_Filter_4",
            description="Out-of-range filter for policy sequence test",
        )
        with pytest.raises(ValueError, match="out of bounds"):
            add_filter_to_interface(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                filter_id=out_of_range_filter.id,
                interface_id=interface.id,
                policy_sequence=5,
                enable=True,
                direction="in",
            )

        update_filter_interface(
            actor=request_with_session.user,
            tenant_id=request_with_session.tenant_id,
            filter_interface_id=second_link.id,
            policy_sequence=1,
        )

        first_link.refresh_from_db()
        second_link.refresh_from_db()
        third_link.refresh_from_db()

        assert first_link.policy_sequence == 2
        assert second_link.policy_sequence == 1
        assert third_link.policy_sequence == 3


"""
====================================================================
Linking filters to interfaces: who may link which filter
====================================================================
"""


# A tenant with an interface, and a user with the given role in it (or no role).
@pytest.fixture
def tenant_interface(db, create_testing_tenant, superuser):
    def make(role, username):
        tenant = Tenant.objects.create(tenant_name=f"{username} tenant")
        user = get_user_model().objects.create_user(username=username, password="x")
        if role:
            TenantUserMember.objects.create(user=user, tenant=tenant, role=role)
        device = create_device(
            actor=superuser, tenant_id=tenant.id, name=f"{username}-device", platform="juniper", description=""
        )
        interface = create_interface(
            actor=superuser, tenant_id=tenant.id, name="ge-0/0/0", description="", device_id=device.id, type=""
        )
        return tenant, user, interface

    return make


def link(actor, tenant_id, filter_obj, interface):
    return add_filter_to_interface(
        actor=actor,
        tenant_id=tenant_id,
        filter_id=filter_obj.id,
        interface_id=interface.id,
        policy_sequence=1,
        enable=True,
        direction="in",
    )


def test_a_tenant_admin_can_link_a_global_filter_to_their_interface(superuser, tenant_interface):
    tenant, admin, interface = tenant_interface(TenantUserMember.TenantRole.ADMIN, "link-global-admin")
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="link-global", description="")

    link(admin, tenant.id, global_filter, interface)

    assert FilterInterface.objects.filter(interface=interface, filter=global_filter, policy_sequence=1).exists()


def test_a_tenant_admin_can_update_a_global_filter_link_on_their_interface(superuser, tenant_interface):
    tenant, admin, interface = tenant_interface(TenantUserMember.TenantRole.ADMIN, "update-global-admin")
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="update-global", description="")
    link(admin, tenant.id, global_filter, interface)
    filter_interface = FilterInterface.objects.get(interface=interface, filter=global_filter)

    updated_link = update_filter_interface(
        actor=admin,
        tenant_id=tenant.id,
        filter_interface_id=filter_interface.id,
        policy_sequence=1,
        enable=False,
    )

    assert updated_link.enable is False


def test_a_tenant_admin_can_link_their_own_filter(tenant_interface):
    tenant, admin, interface = tenant_interface(TenantUserMember.TenantRole.ADMIN, "link-own-admin")
    own_filter = create_filter(actor=admin, tenant_id=tenant.id, name="link-own", description="")

    link(admin, tenant.id, own_filter, interface)

    assert FilterInterface.objects.filter(interface=interface, filter=own_filter).exists()


def test_a_user_without_write_access_can_not_link_a_global_filter(superuser, tenant_interface):
    tenant, member, interface = tenant_interface(TenantUserMember.TenantRole.MEMBER, "link-global-member")
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="link-global-ro", description="")

    with pytest.raises(PermissionDenied):
        link(member, tenant.id, global_filter, interface)

    assert not FilterInterface.objects.filter(interface=interface).exists()


def test_a_filter_from_another_tenant_can_not_be_linked(superuser, tenant_interface):
    tenant, admin, interface = tenant_interface(TenantUserMember.TenantRole.ADMIN, "link-other-admin")
    other_tenant = Tenant.objects.create(tenant_name="link-other tenant")
    other_filter = create_filter(actor=superuser, tenant_id=other_tenant.id, name="link-other", description="")

    with pytest.raises(PermissionDenied):
        link(admin, tenant.id, other_filter, interface)

    assert not FilterInterface.objects.filter(interface=interface).exists()


def test_a_tenant_admin_can_not_link_to_an_interface_of_another_tenant(superuser, tenant_interface):
    tenant, admin, _interface = tenant_interface(TenantUserMember.TenantRole.ADMIN, "link-iface-admin")
    other_tenant, _other_user, other_interface = tenant_interface(None, "link-iface-other")
    global_filter = create_filter(actor=superuser, tenant_id=GLOBAL_TENANT_ID, name="link-global-x", description="")

    with pytest.raises(PermissionDenied):
        link(admin, tenant.id, global_filter, other_interface)

    link(superuser, other_tenant.id, global_filter, other_interface)
    filter_interface = FilterInterface.objects.get(interface=other_interface, filter=global_filter)

    with pytest.raises(PermissionDenied):
        update_filter_interface(
            actor=admin,
            tenant_id=tenant.id,
            filter_interface_id=filter_interface.id,
            enable=False,
        )
