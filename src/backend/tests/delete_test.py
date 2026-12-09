import pytest

from backend.objects.attributes.address import Address
from backend.objects.attributes.address_group import AddressGroup
from backend.objects.attributes.service import Service
from backend.objects.attributes.service_group import ServiceGroup
from backend.objects.attributes.tag import Tag
from backend.objects.filters.filter import Filter
from backend.objects.filters.rule import Rule
from backend.objects.tenant_objects.device import Device
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.interface import Interface
from backend.services.delete import (
    delete_address,
    delete_address_group,
    delete_device,
    delete_filter,
    delete_interface,
    delete_rule,
    delete_service,
    delete_service_group,
    delete_tag_from_tenant,
)
from backend.services.filter_objects.create_filter_objects import create_filter
from backend.services.membership import add_filter_to_interface, remove_filters_from_interface


@pytest.mark.django_db
class TestDelete:
    def test_delete_address(self, request_with_session, sample_addresses):
        for address in sample_addresses:
            address_id = address.id
            assert Address.objects.filter(id=address_id).exists()

            delete_address(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_id=address_id,
            )

            assert Address.objects.filter(id=address_id).exists() is False

    def test_delete_address_group(self, request_with_session, sample_address_group):
        for address_group in sample_address_group:
            address_group_id = address_group.id
            assert AddressGroup.objects.filter(id=address_group_id).exists()

            delete_address_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                address_group_id=address_group_id,
            )

            assert AddressGroup.objects.filter(id=address_group_id).exists() is False

    def test_delete_service(self, request_with_session, sample_services):
        for service in sample_services:
            service_id = service.id
            assert Service.objects.filter(id=service_id).exists()

            delete_service(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                service_id=service_id,
            )

            assert Service.objects.filter(id=service_id).exists() is False

    def test_delete_service_group(self, request_with_session, realistic_acl_service_groups):
        for service_group in realistic_acl_service_groups:
            service_group_id = service_group.id
            assert ServiceGroup.objects.filter(id=service_group_id).exists()

            delete_service_group(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                service_group_id=service_group_id,
            )

            assert ServiceGroup.objects.filter(id=service_group_id).exists() is False

    def test_delete_tag_from_tenant(self, request_with_session, sample_tags):
        for tag in sample_tags:
            tag_id = tag.id
            assert Tag.objects.filter(id=tag_id).exists()

            deleted_count = delete_tag_from_tenant(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                tag_id=tag_id,
            )

            assert deleted_count >= 1
            assert Tag.objects.filter(id=tag_id).exists() is False

    def test_delete_rule(self, request_with_session, sample_rules):
        for rule in sample_rules:
            rule_id = rule.id
            assert Rule.objects.filter(id=rule_id).exists()

            delete_rule(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                rule_id=rule_id,
            )

            assert Rule.objects.filter(id=rule_id).exists() is False

    def test_delete_device(self, request_with_session, sample_devices):
        for device in sample_devices:
            device_id = device.id
            assert Device.objects.filter(id=device_id).exists()

            result = delete_device(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                device_id=device_id,
            )

            assert result == {"status": "success", "device": {"id": device_id}}
            assert Device.objects.filter(id=device_id).exists() is False

    def test_delete_interface(self, request_with_session, sample_interfaces):
        for interface in sample_interfaces:
            interface_id = interface.id
            assert Interface.objects.filter(id=interface_id).exists()

            result = delete_interface(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                interface_id=interface_id,
            )

            assert result == {"status": "success", "interface": {"id": interface_id}}
            assert Interface.objects.filter(id=interface_id).exists() is False

    def test_delete_filter(self, request_with_session, sample_filters):
        for filter_obj in sample_filters:
            filter_id = filter_obj.id
            assert Filter.objects.filter(id=filter_id).exists()

            result = delete_filter(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                filter_id=filter_id,
            )

            assert result == {"status": "success", "filter": {"id": filter_id}}
            assert Filter.objects.filter(id=filter_id).exists() is False

    def test_delete_rule_invalid_id(self, request_with_session):
        with pytest.raises(ValueError, match=r"Rule with id=999999 does not exist"):
            delete_rule(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                rule_id=999999,
            )

    def test_delete_device_invalid_id(self, request_with_session):
        with pytest.raises(ValueError, match=r"Device with id=999999 does not exist"):
            delete_device(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                device_id=999999,
            )

    def test_delete_interface_invalid_id(self, request_with_session):
        with pytest.raises(ValueError, match=r"Interface with id=999999 does not exist"):
            delete_interface(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                interface_id=999999,
            )

    def test_delete_filter_invalid_id(self, request_with_session):
        with pytest.raises(ValueError, match=r"Filter with id=999999 does not exist"):
            delete_filter(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                filter_id=999999,
            )

    def test_delete_tag_from_tenant_invalid_id(self, request_with_session):
        with pytest.raises(ValueError, match=r"Tag with id=999999 does not exist"):
            delete_tag_from_tenant(
                actor=request_with_session.user,
                tenant_id=request_with_session.tenant_id,
                tag_id=999999,
            )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("operation", "removed_indices"),
    [("delete", [1]), ("unlink", [1]), ("unlink", [1, 2]), ("unlink", [0, 1, 2, 3]), ("unlink", [])],
)
def test_deleting_a_filter_renumbers_the_interface_links(
    request_with_session, sample_interfaces, operation, removed_indices
):
    user, tenant_id = request_with_session.user, request_with_session.tenant_id
    interface = sample_interfaces[0]
    filters = [
        create_filter(actor=user, tenant_id=tenant_id, name=f"renumber-{index}", description="") for index in range(4)
    ]
    for direction in ("in", "out"):
        for sequence, filter_obj in enumerate(filters, start=1):
            add_filter_to_interface(
                actor=user,
                tenant_id=tenant_id,
                filter_id=filter_obj.id,
                interface_id=interface.id,
                policy_sequence=sequence,
                enable=True,
                direction=direction,
            )

    if operation == "delete":
        for index in removed_indices:
            delete_filter(user, tenant_id, filters[index].id)
    else:
        remove_filters_from_interface(
            actor=user,
            tenant_id=tenant_id,
            filter_ids=[filters[index].id for index in removed_indices],
            interface_id=interface.id,
            direction="in",
        )
        assert Filter.objects.filter(id__in=[filter_obj.id for filter_obj in filters]).count() == len(filters)

    for direction in ("in", "out"):
        links = FilterInterface.objects.filter(interface=interface, direction=direction).order_by("policy_sequence")
        remaining_filters = [
            filter_obj
            for index, filter_obj in enumerate(filters)
            if index not in removed_indices or (operation == "unlink" and direction == "out")
        ]
        assert list(links.values_list("filter_id", "policy_sequence")) == [
            (filter_obj.id, sequence) for sequence, filter_obj in enumerate(remaining_filters, start=1)
        ]
