from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from backend.objects.tenant_objects.device import Device
from backend.objects.tenant_objects.device_group import DeviceGroup
from backend.objects.tenant_objects.interface import Interface
from backend.objects.tenant_objects.interface_direction import InterfaceDirection
from backend.objects.tenant_objects.tenant import Tenant
from backend.services.helper_user_tenant import can_access_device, require_superadmin, require_write_tenant
from backend.services.validation import validation_error_message
from backend.utils.logger import set_up_logger

logger = set_up_logger(__name__)


@transaction.atomic
def create_tenant(actor: User, name: str):
    require_superadmin(actor)
    tenant = Tenant.objects.create(tenant_name=name)
    logger.info(f"Tenant created: {tenant}")
    return tenant


@transaction.atomic
def create_device(*, actor: User, tenant_id: int, name: str, platform: str, description: str) -> Device:

    require_write_tenant(actor, tenant_id)
    if not can_access_device(actor, tenant_id, tenant_id):
        raise PermissionDenied("You do not have permission to create devices in this tenant.")

    device = Device(
        name=name,
        # Platforms are stored lowercase without surrounding spaces, so " Juniper " is saved as "juniper"
        platform=platform.strip().lower(),
        description=description,
        tenant_id=tenant_id,
    )
    try:
        device.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"Device validation failed: {e.message_dict}")
        raise ValueError(validation_error_message(e)) from e

    device.save()
    logger.info(f"Created {device} for tenant={device.tenant_id}")
    return device


@transaction.atomic
def get_or_create_device(*, actor: User, tenant_id: int, name: str, platform: str, description: str) -> Device:
    require_write_tenant(actor, tenant_id)
    if not can_access_device(actor, tenant_id, tenant_id):
        raise PermissionDenied("You do not have permission to access devices in this tenant.")

    # Device names are unique per tenant, so an existing device is looked up by name only
    device = Device.objects.filter(name=name, tenant_id=tenant_id).first()
    if device is not None:
        logger.info(f"Retrieved existing {device} for tenant={device.tenant_id}")
        return device

    # A new device goes through create_device, so it is validated and an invalid platform gives a readable error
    return create_device(actor=actor, tenant_id=tenant_id, name=name, platform=platform, description=description)


@transaction.atomic
def create_device_group(*, actor: User, tenant_id: int, name: str, description: str) -> DeviceGroup:
    require_write_tenant(actor, tenant_id)

    device_group = DeviceGroup(
        name=name,
        description=description,
        tenant_id=tenant_id,
    )
    try:
        device_group.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"Device Group validation failed: {e.message_dict}")
        raise ValueError(e.message_dict) from e

    device_group.save()
    logger.info(f"Created {device_group} for tenant={device_group.tenant_id}")
    return device_group


@transaction.atomic
def get_or_create_device_group(*, actor: User, tenant_id: int, name: str, description: str) -> DeviceGroup:
    require_write_tenant(actor, tenant_id)

    device_group, created = DeviceGroup.objects.get_or_create(
        name=name,
        description=description,
        tenant_id=tenant_id,
    )
    if created:
        logger.info(f"Created {device_group} for tenant={device_group.tenant_id}")
    else:
        logger.info(f"Retrieved existing {device_group} for tenant={device_group.tenant_id}")
    return device_group


@transaction.atomic
def create_interface(
    *, actor: User, tenant_id: int, name: str, description: str, device_id: int, type: str, VRF: str | None = None
) -> Interface:
    require_write_tenant(actor, tenant_id)
    device = Device.objects.filter(id=device_id).first()
    if device is None or not can_access_device(actor, tenant_id, device.tenant_id):
        raise ValueError(f"Device with id={device_id} does not exist in tenant={tenant_id}.")

    interface = Interface(
        name=name,
        description=description,
        device_id=device_id,
        type=type,
        VRF=VRF,
    )
    try:
        interface.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"Interface validation failed: {e.message_dict}")
        raise ValueError(validation_error_message(e, object_label="Interface")) from e

    interface.save()
    logger.info(f"Created {interface} for device={interface.device_id}")
    interface_direction_in = InterfaceDirection(interface=interface, direction="in")
    interface_direction_out = InterfaceDirection(interface=interface, direction="out")
    interface_direction_in.save()
    interface_direction_out.save()
    try:
        interface_direction_in.full_clean()
        interface_direction_out.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"InterfaceDirection validation failed: {e.message_dict}")
        raise ValueError(e.message_dict) from e
    logger.info(f"Created InterfaceDirection for {interface} with directions 'in' and 'out'")
    return interface


@transaction.atomic
def get_or_create_interface(
    *, actor: User, tenant_id: int, name: str, description: str, device_id: int, type: str, VRF: str | None = None
) -> tuple[Interface, bool, InterfaceDirection, bool, InterfaceDirection, bool]:
    require_write_tenant(actor, tenant_id)
    device = Device.objects.filter(id=device_id).first()
    if device is None or not can_access_device(actor, tenant_id, device.tenant_id):
        raise ValueError(f"Device with id={device_id} does not exist in tenant={tenant_id}.")

    # Interface names are unique per device, so an existing interface is looked up by name only
    interface, created = Interface.objects.get_or_create(
        name=name,
        device_id=device_id,
        defaults={"description": description, "type": type, "VRF": VRF},
    )
    if created:
        logger.info(f"Created {interface} for device={interface.device_id}")
    else:
        logger.info(f"Retrieved existing {interface} for device={interface.device_id}")
    interface_direction_in, created_in = InterfaceDirection.objects.get_or_create(interface=interface, direction="in")
    interface_direction_out, created_out = InterfaceDirection.objects.get_or_create(
        interface=interface, direction="out"
    )
    if created_in:
        logger.info(f"Created InterfaceDirection for {interface} with direction 'in'")
    if created_out:
        logger.info(f"Created InterfaceDirection for {interface} with direction 'out'")
    return interface, created, interface_direction_in, created_in, interface_direction_out, created_out
