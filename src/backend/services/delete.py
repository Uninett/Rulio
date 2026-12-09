from django.contrib.auth.models import User
from django.db import transaction

from backend.objects.attributes.address import Address
from backend.objects.attributes.address_group import AddressGroup
from backend.objects.attributes.mixin.taggable_mixin import TaggableMixin
from backend.objects.attributes.service import Service
from backend.objects.attributes.service_group import ServiceGroup
from backend.objects.attributes.tag import Tag
from backend.objects.filters.filter import Filter
from backend.objects.filters.rule import Rule
from backend.objects.tenant_objects.device import Device
from backend.objects.tenant_objects.device_group import DeviceGroup
from backend.objects.tenant_objects.filter_interface import FilterInterface
from backend.objects.tenant_objects.interface import Interface
from backend.objects.tenant_objects.tenant import Tenant
from backend.services.get import get_object_by_type_and_id
from backend.services.helper_user_tenant import can_access_device, require_superadmin, require_write_tenant
from backend.utils.logger import set_up_logger

logger = set_up_logger(__name__)


@transaction.atomic
def clear_all_tags_from_object(actor: User, tenant_id: int, object_id: int, object_type: str) -> int:
    require_write_tenant(actor, tenant_id)

    obj = get_object_by_type_and_id(actor, tenant_id, object_type, object_id)
    if not isinstance(obj, TaggableMixin):
        raise TypeError(f"Object of type {object_type} does not support tagging.")

    deleted_count = obj.clear_tags()
    logger.info(f"Cleared {deleted_count} tags from {object_type} with id={object_id}.")
    return deleted_count


@transaction.atomic
def remove_tag_from_object(actor: User, tenant_id: int, object_id: int, object_type: str, tag_id: int) -> int:
    require_write_tenant(actor, tenant_id)

    obj = get_object_by_type_and_id(actor, tenant_id, object_type, object_id)
    if not isinstance(obj, TaggableMixin):
        raise TypeError(f"Object of type {object_type} does not support tagging.")

    try:
        tag = Tag.objects.get(id=tag_id)
    except Tag.DoesNotExist:
        raise ValueError(f"Tag with id={tag_id} does not exist.")

    deleted_count = obj.remove_tag(tag)
    logger.info(
        f"Removed tag id={tag_id} from {object_type} with id={object_id}. Deleted connections: {deleted_count}."
    )
    return deleted_count


@transaction.atomic
def delete_tag_from_tenant(
    actor: User,
    tenant_id: int,
    tag_id: int,
) -> int:
    require_write_tenant(actor, tenant_id)

    try:
        tag = Tag.objects.get(id=tag_id, tenant_id=tenant_id)
    except Tag.DoesNotExist:
        raise ValueError(f"Tag with id={tag_id} does not exist in tenant={tenant_id}.")

    deleted_count, _ = tag.delete()
    logger.info(f"Deleted tag id={tag_id} from tenant={tenant_id}. Deleted connections: {deleted_count}.")
    return deleted_count


@transaction.atomic
def delete_address(actor: User, tenant_id: int, address_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        address = Address.objects.get(id=address_id, tenant_id=tenant_id)
    except Address.DoesNotExist:
        raise ValueError(f"Address with id={address_id} does not exist in tenant={tenant_id}.")

    address.delete()
    logger.info(f"Deleted address id={address_id} from tenant={tenant_id}.")


@transaction.atomic
def delete_address_group(actor: User, tenant_id: int, address_group_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        address_group = AddressGroup.objects.get(id=address_group_id, tenant_id=tenant_id)
    except AddressGroup.DoesNotExist:
        raise ValueError(f"Address group with id={address_group_id} does not exist in tenant={tenant_id}.")

    address_group.delete()
    logger.info(f"Deleted address group id={address_group_id} from tenant={tenant_id}.")


@transaction.atomic
def delete_service(actor: User, tenant_id: int, service_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        service = Service.objects.get(id=service_id, tenant_id=tenant_id)
    except Service.DoesNotExist:
        raise ValueError(f"Service with id={service_id} does not exist in tenant={tenant_id}.")

    service.delete()
    logger.info(f"Deleted service id={service_id} from tenant={tenant_id}.")


@transaction.atomic
def delete_service_group(actor: User, tenant_id: int, service_group_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        service_group = ServiceGroup.objects.get(id=service_group_id, tenant_id=tenant_id)
    except ServiceGroup.DoesNotExist:
        raise ValueError(f"Service group with id={service_group_id} does not exist in tenant={tenant_id}.")

    service_group.delete()
    logger.info(f"Deleted service group id={service_group_id} from tenant={tenant_id}.")


@transaction.atomic
def delete_rule(actor: User, tenant_id: int, rule_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        rule = Rule.objects.get(id=rule_id, tenant_id=tenant_id)
    except Rule.DoesNotExist:
        raise ValueError(f"Rule with id={rule_id} does not exist in tenant={tenant_id}.")

    rule.delete()
    logger.info(f"Deleted rule id={rule_id} from tenant={tenant_id}.")


@transaction.atomic
def delete_tenant(actor: User, tenant_id: int) -> None:
    require_superadmin(actor)
    try:
        tenant = Tenant.objects.get(id=tenant_id)
    except Tenant.DoesNotExist:
        raise ValueError(f"Tenant with id={tenant_id} does not exist.")

    tenant.delete()
    logger.info(f"Deleted tenant id={tenant_id}.")


@transaction.atomic
def delete_device(actor: User, tenant_id: int, device_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    device = Device.objects.filter(id=device_id).first()
    if device is None or not can_access_device(actor, tenant_id, device.tenant_id):
        raise ValueError(f"Device with id={device_id} does not exist in tenant={tenant_id}.")

    device.delete()
    logger.info(f"Deleted device id={device_id} from tenant={tenant_id}.")
    return {"status": "success", "device": {"id": device_id}}


@transaction.atomic
def delete_interface(actor: User, tenant_id: int, interface_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    interface = Interface.objects.select_related("device").filter(id=interface_id).first()
    if interface is None or not can_access_device(actor, tenant_id, interface.device.tenant_id):
        raise ValueError(f"Interface with id={interface_id} does not exist in tenant={tenant_id}.")

    interface.delete()
    logger.info(f"Deleted interface id={interface_id} from tenant={tenant_id}.")
    return {"status": "success", "interface": {"id": interface_id}}


@transaction.atomic
def delete_device_group(actor: User, tenant_id: int, device_group_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        device_group = DeviceGroup.objects.get(id=device_group_id, tenant_id=tenant_id)
    except DeviceGroup.DoesNotExist:
        raise ValueError(f"Device group with id={device_group_id} does not exist in tenant={tenant_id}.")

    device_group.delete()
    logger.info(f"Deleted device group id={device_group_id} from tenant={tenant_id}.")
    return {"status": "success", "device_group": {"id": device_group_id}}


def _renumber_interface_direction(interface_direction_id: int) -> None:
    links = FilterInterface.objects.filter(interface_direction_id=interface_direction_id).order_by(
        "policy_sequence", "id"
    )
    for sequence, link_id in enumerate(links.values_list("id", flat=True), start=1):
        FilterInterface.objects.filter(id=link_id).exclude(policy_sequence=sequence).update(policy_sequence=sequence)


@transaction.atomic
def delete_filter(actor: User, tenant_id: int, filter_id: int) -> None:
    require_write_tenant(actor, tenant_id)
    try:
        filter_obj = Filter.objects.get(id=filter_id, tenant_id=tenant_id)
    except Filter.DoesNotExist:
        raise ValueError(f"Filter with id={filter_id} does not exist in tenant={tenant_id}.")

    # Deleting the filter also deletes its interface links, so the links left in each affected interface direction
    # are numbered 1..n again, keeping their order, instead of leaving gaps.
    affected_direction_ids = set(
        FilterInterface.objects.filter(filter=filter_obj).values_list("interface_direction_id", flat=True)
    )
    filter_obj.delete()
    for interface_direction_id in affected_direction_ids:
        _renumber_interface_direction(interface_direction_id)
    logger.info(f"Deleted filter id={filter_id} from tenant={tenant_id}.")
    return {"status": "success", "filter": {"id": filter_id}}
