from datetime import UTC, datetime

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from backend.objects.filters.filter import Filter
from backend.objects.filters.rule import Rule
from backend.objects.filters.version_control import VersionControl
from backend.services.helper_user_tenant import get_tenant_by_id, require_write_tenant
from backend.services.update import update_rule_sequence
from backend.utils.logger import set_up_logger

logger = set_up_logger(__name__)


@transaction.atomic
def create_rule(
    *,
    actor: User,
    filter: Filter,
    tenant_id: int,
    name: str,
    description: str,
    action: str,
    enable: bool,
    log_type: str,
    hit_count: int,
    rule_sequence: int = 0,
) -> Rule:
    require_write_tenant(actor, tenant_id)
    if filter.tenant_id != tenant_id:
        raise ValueError("A rule must belong to the same tenant as its filter.")
    tenant = get_tenant_by_id(tenant_id)
    now = datetime.now(UTC)
    try:
        if rule_sequence == 0:
            # If rule_sequence is 0, we will append the new rule to the end of the sequence.
            rule_sequence = Rule.objects.filter(filter=filter, tenant=tenant).count() + 1
        rule = Rule(
            name=name,
            description=description,
            filter=filter,
            tenant=tenant,
            action=action,
            enable=enable,
            log_type=log_type,
            hit_count=hit_count,
            rule_sequence=rule_sequence,
            date_created=now,
            date_changed=now,
            created_by=actor.id,
            changed_by=actor.id,
        )
        try:
            rule.full_clean()
        except DjangoValidationError as e:
            logger.warning(f"Rule validation failed: {e.message_dict}")
            raise ValueError(e.message_dict) from e

        rule.save()
        update_rule_sequence(actor=actor, tenant_id=tenant_id, rule=rule, new_sequence=rule_sequence)
        logger.info(f"Created {rule} for tenant={rule.tenant_id}")
        return rule
    except IntegrityError as e:
        logger.warning(f"Rule creation failed due to integrity error: {e}")
        raise ValueError("Rule creation failed due to integrity error.") from e


@transaction.atomic
def get_or_create_rule(
    *,
    actor: User,
    filter: Filter,
    tenant_id: int,
    name: str,
    description: str,
    action: str,
    enable: bool,
    log_type: str,
    hit_count: int,
    rule_sequence: int,
    request_type: str | None = "standard",
) -> tuple[Rule, bool]:
    require_write_tenant(actor, tenant_id)
    if filter.tenant_id != tenant_id:
        raise ValueError("A rule must belong to the same tenant as its filter.")
    rule, created = Rule.objects.get_or_create(
        filter=filter,
        tenant_id=tenant_id,
        name=name,
        defaults={
            "description": description,
            "action": action,
            "enable": enable,
            "log_type": log_type,
            "hit_count": hit_count,
            "rule_sequence": 0,
            "date_created": datetime.now(UTC),
            "date_changed": datetime.now(UTC),
            "created_by": actor.id,
            "changed_by": actor.id,
        },
    )
    if created:
        rule.full_clean()
        update_rule_sequence(actor=actor, tenant_id=tenant_id, rule=rule, new_sequence=rule_sequence)
        if request_type != "seeding":
            logger.info(f"Created {rule} for tenant={rule.tenant_id}")
    else:
        if request_type != "seeding":
            logger.info(f"Found existing {rule} for tenant={rule.tenant_id}")
    return rule, created


@transaction.atomic
def create_filter(
    *,
    actor: User,
    tenant_id: int,
    name: str,
    description: str,
) -> Filter:
    require_write_tenant(actor, tenant_id)
    tenant = get_tenant_by_id(tenant_id)
    filter_obj = Filter(
        name=name,
        description=description,
        tenant=tenant,
    )
    try:
        filter_obj.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"Filter validation failed: {e.message_dict}")
        raise ValueError(e.message_dict) from e

    filter_obj.save()
    logger.info(f"Created {filter_obj} for tenant={filter_obj.tenant_id}")
    return filter_obj


@transaction.atomic
def get_or_create_filter(
    *,
    actor: User,
    tenant_id: int,
    name: str,
    description: str,
    request_type: str | None = "standard",
) -> tuple[Filter, bool]:
    require_write_tenant(actor, tenant_id)
    filter_obj, created = Filter.objects.get_or_create(
        tenant_id=tenant_id,
        name=name,
        defaults={
            "description": description,
        },
    )
    if created:
        filter_obj.full_clean()
        if request_type != "seeding":
            logger.info(f"Created {filter_obj} for tenant={filter_obj.tenant_id}")
    else:
        if request_type != "seeding":
            logger.info(f"Found existing {filter_obj} for tenant={filter_obj.tenant_id}")
    return filter_obj, created


@transaction.atomic
def create_version_control(
    *,
    actor: User,
    tenant_id: int,
    filter: Filter,
) -> VersionControl:
    require_write_tenant(actor, tenant_id)
    tenant = get_tenant_by_id(tenant_id)
    version_control = VersionControl(
        filter=filter,
        tenant=tenant,
        datetime=datetime.now(UTC),
    )
    try:
        version_control.full_clean()
    except DjangoValidationError as e:
        logger.warning(f"VersionControl validation failed: {e.message_dict}")
        raise ValueError(e.message_dict) from e

    version_control.save()
    logger.info(f"Created {version_control} for tenant={version_control.tenant_id}")
    return version_control
