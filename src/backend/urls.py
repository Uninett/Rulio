"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.http import HttpResponse
from django.urls import path

from backend.views.generate_config import check_interface_config_generation, download_interface_configs
from backend.views.interfaces_page import (
    discard_interface_filter_draft_view,
    get_interface_filter_selector_modal,
    interface_view,
    save_interface_filter_draft_view,
    stage_interface_filters_view,
    toggle_interface_filter_enable_view,
)
from backend.views.rule_page import (
    delete_rule_view,
    discard_rule_draft_view,
    get_rule_page,
    get_rule_selector_modal,
    get_rules_content,
    post_rule_view,
    reorder_rule_view,
    save_rule_draft_view,
    toggle_rule_enable_view,
    update_rule_view,
)
from backend.views.tools_page import get_tools_page, get_unused_objects_page

from .api import (
    api,
)
from .views.device_groups import (
    delete_device_group_view,
    post_device_group_view,
    update_device_group_view,
)
from .views.devices_page import (
    delete_device_view,
    get_device_interfaces_modal,
    get_devices_page,
    post_device_view,
    update_device_view,
)
from .views.filters_page import (
    delete_filter_view,
    discard_all_drafts_view,
    discard_filter_draft_view,
    get_filters_content,
    get_filters_page,
    post_filter_view,
    save_all_drafts_view,
    save_filter_draft_view,
    update_filter_view,
)
from .views.management_page import (
    get_management_page,
)
from .views.management_tenants import delete_tenant_view, get_management_tenants, post_tenant_view, update_tenant_view
from .views.management_users import delete_user_view, get_management_users, post_user_view, update_user_view
from .views.modal_add import (
    get_add_modal,
    get_add_modal_form_content,
)
from .views.modal_update import (
    get_update_modal,
)
from .views.objects_address_groups import (
    delete_address_group_view,
    post_address_group_view,
    update_address_group_view,
)
from .views.objects_addresses import (
    delete_address_view,
    get_objects_addresses,
    post_address_view,
    update_address_view,
)
from .views.objects_page import (
    get_objects_page,
)
from .views.objects_service_groups import (
    delete_service_group_view,
    post_service_group_view,
    update_service_group_view,
)
from .views.objects_services import (
    delete_service_view,
    get_objects_services,
    post_service_view,
    update_service_view,
)
from .views.session import (
    get_login_page,
    logout_view,
    set_tenant_view,
)
from .views.tags_page import (
    delete_tag_view,
    get_tags_page,
    post_tag_view,
    update_tag_view,
)


def health_check(request):
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
    path("login/", get_login_page, name="login"),
    path("logout/", logout_view, name="logout"),
    path("set-tenant/", set_tenant_view, name="set-tenant"),
    # Management
    path("management/", get_management_page, name="management-page"),
    path("management/users/", get_management_users, name="management-users"),
    path("management/users/create/", post_user_view, name="post-user-view"),
    path("management/users/<int:object_id>/update/", update_user_view, name="update-user-view"),
    path("management/users/<int:object_id>/delete/", delete_user_view, name="delete-user-view"),
    path("management/tenants/", get_management_tenants, name="management-tenants"),
    path("management/tenants/create/", post_tenant_view, name="post-tenant-view"),
    path("management/tenants/<int:object_id>/update/", update_tenant_view, name="update-tenant-view"),
    path("management/tenants/<int:object_id>/delete/", delete_tenant_view, name="delete-tenant-view"),
    # Device Page
    path("devices/", get_devices_page, name="devices"),
    path("devices/add/", post_device_view, name="post-device-view"),
    path("devices/<int:object_id>/update/", update_device_view, name="update-device-view"),
    path("devices/<int:object_id>/delete/", delete_device_view, name="delete-device-view"),
    path("device-groups/add/", post_device_group_view, name="post-device-group-view"),
    path("device-groups/<int:object_id>/update/", update_device_group_view, name="update-device-group-view"),
    path("device-groups/<int:object_id>/delete/", delete_device_group_view, name="delete-device-group-view"),
    # Device Interface Page
    path("modal/devices/<int:device_id>/interfaces/", get_device_interfaces_modal, name="device-interfaces-modal"),
    path("modal/devices/interfaces/draft/", get_device_interfaces_modal, name="new-device-interfaces-modal"),
    # Interface
    path(
        "devices/interfaces/<int:interface_id>/",
        interface_view,
        name="interface-view",
    ),
    path(
        "devices/interfaces/<int:interface_id>/filters/<str:direction>/stage/",
        stage_interface_filters_view,
        name="stage-interface-filters-view",
    ),
    path(
        "devices/interfaces/<int:interface_id>/filters/<str:direction>/<str:row_key>/toggle-enable/",
        toggle_interface_filter_enable_view,
        name="toggle-interface-filter-enable-view",
    ),
    path(
        "devices/interfaces/<int:interface_id>/save/",
        save_interface_filter_draft_view,
        name="save-interface-filter-draft-view",
    ),
    path(
        "devices/interfaces/<int:interface_id>/discard/",
        discard_interface_filter_draft_view,
        name="discard-interface-filter-draft-view",
    ),
    path(
        "devices/interfaces/<int:interface_id>/check-config/",
        check_interface_config_generation,
        name="check-interface-config",
    ),
    path(
        "devices/interfaces/<int:interface_id>/download-config/",
        download_interface_configs,
        name="download-interface-config",
    ),
    # Filters Page
    path("filters/", get_filters_page, name="filters"),
    path("filters/create/", post_filter_view, name="post-filter-view"),
    path("filters/<str:row_key>/update/", update_filter_view, name="update-filter-view"),
    path("filters/content/", get_filters_content, name="filters-content"),
    path("filters/<str:row_key>/delete/", delete_filter_view, name="delete-filter-view"),
    path("filters/save/", save_filter_draft_view, name="save-filter-draft-view"),
    path("filters/discard/", discard_filter_draft_view, name="discard-filter-draft-view"),
    path("filters/save-all/", save_all_drafts_view, name="save-all-drafts-view"),
    path("filters/discard-all/", discard_all_drafts_view, name="discard-all-drafts-view"),
    # Objects Page: Address
    path("objects/", get_objects_page, name="objects"),
    path("objects/addresses/", get_objects_addresses, name="objects-addresses"),
    path("addresses/create/", post_address_view, name="post-address-view"),
    path("addresses/<int:object_id>/update/", update_address_view, name="update-address-view"),
    path("addresses/<int:object_id>/delete/", delete_address_view, name="delete-address-view"),
    path("address-groups/create/", post_address_group_view, name="post-address-group-view"),
    path("address-groups/<int:object_id>/update/", update_address_group_view, name="update-address-group-view"),
    path("address-groups/<int:object_id>/delete/", delete_address_group_view, name="delete-address-group-view"),
    # Objects Page: Service
    path("objects/services/", get_objects_services, name="objects-services"),
    path("services/create/", post_service_view, name="post-service-view"),
    path("services/<int:object_id>/update/", update_service_view, name="update-service-view"),
    path("services/<int:object_id>/delete/", delete_service_view, name="delete-service-view"),
    path("service-groups/create/", post_service_group_view, name="post-service-group-view"),
    path("service-groups/<int:object_id>/update/", update_service_group_view, name="update-service-group-view"),
    path("service-groups/<int:object_id>/delete/", delete_service_group_view, name="delete-service-group-view"),
    # Tags Page
    path("tags/", get_tags_page, name="tags"),
    path("tags/create/", post_tag_view, name="post-tag-view"),
    path("tags/<int:object_id>/update/", update_tag_view, name="update-tag-view"),
    path("tags/<int:object_id>/delete/", delete_tag_view, name="delete-tag-view"),
    # Tools Page
    path("tools/", get_tools_page, name="tools"),
    path("tools/unused-objects/", get_unused_objects_page, name="unused_objects"),
    # Modal Partial
    path("modal/add/<str:object_type>/", get_add_modal, name="modal-add"),
    path("modal/add/<str:object_type>/<str:type>/form/", get_add_modal_form_content, name="modal-add-form-content"),
    path("modal/update/<str:row_id>/", get_update_modal, name="modal-update"),
    path("modal/rule-selector/<str:selector_type>/", get_rule_selector_modal, name="rule-selector-modal"),
    path(
        "modal/interface-selector/<str:selector_type>/",
        get_interface_filter_selector_modal,
        name="interface-selector-modal",
    ),
    path("filters/<int:filter_id>/rules/", get_rule_page, name="rules-page"),
    path("filters/<int:filter_id>/rules/content/", get_rules_content, name="rules-content"),
    path("rules/create/", post_rule_view, name="post-rule-view"),
    path("filters/<int:filter_id>/rules/reorder/", reorder_rule_view, name="reorder-rule-view"),
    path("filters/<int:filter_id>/rules/<str:row_key>/update/", update_rule_view, name="update-rule-view"),
    path("filters/<int:filter_id>/rules/<str:row_key>/delete/", delete_rule_view, name="delete-rule-view"),
    path(
        "filters/<int:filter_id>/rules/<str:row_key>/toggle-enable/",
        toggle_rule_enable_view,
        name="toggle-rule-enable-view",
    ),
    path("filters/<int:filter_id>/rules/save/", save_rule_draft_view, name="save-rule-draft-view"),
    path("filters/<int:filter_id>/rules/discard/", discard_rule_draft_view, name="discard-rule-draft-view"),
]
