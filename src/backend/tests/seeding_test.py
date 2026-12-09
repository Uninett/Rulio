import pytest

from backend.objects.attributes.address import Address
from backend.objects.attributes.address_group import AddressGroup
from backend.objects.attributes.service import Service
from backend.objects.attributes.service_group import ServiceGroup
from backend.objects.attributes.tag import Tag
from backend.objects.filters.filter import Filter
from backend.objects.filters.rule import Rule
from backend.services.seed.populate import populate_db
from constants import GLOBAL_TENANT_ID


class TestPopulateDB:
    @pytest.mark.django_db
    def seed_counts(self):
        return [
            Tag.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            Address.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            Service.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            AddressGroup.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            ServiceGroup.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            Rule.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
            Filter.objects.filter(tenant_id=GLOBAL_TENANT_ID).count(),
        ]

    @pytest.mark.django_db
    def test_populate_db_creates_seed_data(self, global_authenticated_client, global_request_with_session):
        [
            tag_count_before_seeding,
            address_count_before_seeding,
            service_count_before_seeding,
            address_group_count_before_seeding,
            service_group_count_before_seeding,
            rule_count_before_seeding,
            filter_count_before_seeding,
        ] = self.seed_counts()

        (
            default_tag_count,
            default_address_count,
            default_service_count,
            default_address_group_count,
            default_service_group_count,
            default_rule_count,
            default_filter_count,
        ) = populate_db(actor=global_request_with_session.user, tenant_id=global_request_with_session.tenant_id)

        [
            tag_count_after_seeding,
            address_count_after_seeding,
            service_count_after_seeding,
            address_group_count_after_seeding,
            service_group_count_after_seeding,
            rule_count_after_seeding,
            filter_count_after_seeding,
        ] = self.seed_counts()

        if (
            tag_count_before_seeding == 0
            and address_count_before_seeding == 0
            and service_count_before_seeding == 0
            and address_group_count_before_seeding == 0
            and service_group_count_before_seeding == 0
            and rule_count_before_seeding == 0
            and filter_count_before_seeding == 0
        ):
            assert tag_count_after_seeding > 0
            assert address_count_after_seeding > 0
            assert service_count_after_seeding > 0
            assert address_group_count_after_seeding > 0
            assert service_group_count_after_seeding > 0
            assert rule_count_after_seeding > 0
            assert filter_count_after_seeding > 0

            assert tag_count_after_seeding == default_tag_count
            assert address_count_after_seeding == default_address_count
            assert service_count_after_seeding == default_service_count
            assert address_group_count_after_seeding == default_address_group_count
            assert service_group_count_after_seeding == default_service_group_count
            assert rule_count_after_seeding == default_rule_count
            assert filter_count_after_seeding == default_filter_count
        else:
            assert tag_count_after_seeding >= tag_count_before_seeding
            assert address_count_after_seeding >= address_count_before_seeding
            assert service_count_after_seeding >= service_count_before_seeding
            assert address_group_count_after_seeding >= address_group_count_before_seeding
            assert service_group_count_after_seeding >= service_group_count_before_seeding
            assert rule_count_after_seeding >= rule_count_before_seeding
            assert filter_count_after_seeding >= filter_count_before_seeding

    @pytest.mark.django_db
    def test_populate_db_does_not_create_duplicate_seed_data(self, global_request_with_session):
        populate_db(actor=global_request_with_session.user, tenant_id=global_request_with_session.tenant_id)

        [
            tag_count_after_first_seeding,
            address_count_after_first_seeding,
            service_count_after_first_seeding,
            address_group_count_after_first_seeding,
            service_group_count_after_first_seeding,
            rule_count_after_first_seeding,
            filter_count_after_first_seeding,
        ] = self.seed_counts()

        populate_db(actor=global_request_with_session.user, tenant_id=global_request_with_session.tenant_id)

        [
            tag_count_after_second_seeding,
            address_count_after_second_seeding,
            service_count_after_second_seeding,
            address_group_count_after_second_seeding,
            service_group_count_after_second_seeding,
            rule_count_after_second_seeding,
            filter_count_after_second_seeding,
        ] = self.seed_counts()

        assert tag_count_after_second_seeding == tag_count_after_first_seeding
        assert address_count_after_second_seeding == address_count_after_first_seeding
        assert service_count_after_second_seeding == service_count_after_first_seeding
        assert address_group_count_after_second_seeding == address_group_count_after_first_seeding
        assert service_group_count_after_second_seeding == service_group_count_after_first_seeding
        assert rule_count_after_second_seeding == rule_count_after_first_seeding
        assert filter_count_after_second_seeding == filter_count_after_first_seeding

    @pytest.mark.django_db
    def test_populate_db_recreates_missing_seed_data(self, global_request_with_session):
        (
            default_tag_count,
            default_address_count,
            default_service_count,
            default_address_group_count,
            default_service_group_count,
            default_rule_count,
            default_filter_count,
        ) = populate_db(actor=global_request_with_session.user, tenant_id=global_request_with_session.tenant_id)

        Tag.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        Address.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        Service.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        AddressGroup.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        ServiceGroup.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        Rule.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()
        Filter.objects.filter(tenant_id=GLOBAL_TENANT_ID).delete()

        populate_db(actor=global_request_with_session.user, tenant_id=global_request_with_session.tenant_id)

        [
            tag_count_after_reseeding,
            address_count_after_reseeding,
            service_count_after_reseeding,
            address_group_count_after_reseeding,
            service_group_count_after_reseeding,
            rule_count_after_reseeding,
            filter_count_after_reseeding,
        ] = self.seed_counts()

        assert tag_count_after_reseeding == default_tag_count
        assert address_count_after_reseeding == default_address_count
        assert service_count_after_reseeding == default_service_count
        assert address_group_count_after_reseeding == default_address_group_count
        assert service_group_count_after_reseeding == default_service_group_count
        assert rule_count_after_reseeding == default_rule_count
        assert filter_count_after_reseeding == default_filter_count
