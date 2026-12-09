from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse

from backend.objects.attributes.tag import Tag
from backend.services.attribute_objects.create_attribute_objects import (
    create_service,
)
from backend.services.attribute_objects.get_service_objects import (
    get_all_services_and_groups_with_tags_from_tenant_as_json,
    get_service_group_members,
)
from backend.services.delete import (
    delete_service,
    remove_tag_from_object,
)
from backend.services.get import get_all_tags_from_object, get_object_by_type_and_id
from backend.services.helper_user_tenant import can_write_tenant
from backend.services.membership import add_tag_to_object
from backend.services.update import (
    update_service,
)
from backend.utils.logger import set_up_logger
from backend.views.modal import render_created_membership_item
from backend.views.objects_helpers import get_objects_toolbar_context
from backend.views.session import get_tenant_context
from constants import GLOBAL_TENANT_ID

logger = set_up_logger(__name__)

"""
====================================================================
Objects Page: Service
====================================================================
"""


# Render the Services tab content for the Objects page.
@login_required(login_url="login")
def get_objects_services(request):
    request.session["active_page"] = "objects"
    request.session["objects_active_tool"] = "services"
    object_type = "services"
    return render(
        request,
        "partials/_page_content.html",
        {
            "title": "Services",
            "object_type": object_type,
            "services": get_services_view(request),  # Service data for the page
            **get_objects_toolbar_context(
                "services", add_button_label="Add Service"
            ),  # Render the Objects page with Services as the active tab.
            **get_tenant_context(request),
        },
    )


# Fetch services from the backend and map them to data.
def get_services_view(request):
    tenant_id = request.session.get("current_tenant_id")
    if not tenant_id:
        return {
            "headers": [],
            "rows": [],
        }

    try:
        _, services, service_groups = get_all_services_and_groups_with_tags_from_tenant_as_json(
            actor=request.user,
            tenant_id=int(tenant_id),
            include_global_tenant=True,
        )
    except (ValueError, TimeoutError, OSError):
        return {
            "headers": [],
            "rows": [],
        }

    services = sorted(
        services,
        key=lambda s: (
            getattr(s, "tenant_id", None) != GLOBAL_TENANT_ID,
            (getattr(s, "name", "") or "").lower(),
        ),
    )

    service_groups = sorted(
        service_groups,
        key=lambda g: (
            getattr(g, "tenant_id", None) != GLOBAL_TENANT_ID,
            (getattr(g, "name", "") or "").lower(),
        ),
    )

    headers = ["Type", "Name", "Description", "Protocol", "Port Start", "Port End", "Tags", ""]

    rows = []

    for group in service_groups:
        try:
            service_group_tags = get_all_tags_from_object(
                actor=request.user,
                tenant_id=int(tenant_id),
                object_type="servicegroup",
                object_id=group.id,
            )
        except (ValueError, TimeoutError, OSError):
            service_group_tags = []

        try:
            service_group_members = get_service_group_members(
                actor=request.user,
                tenant_id=int(tenant_id),
                service_group_id=group.id,
            )
        except (ValueError, TimeoutError, OSError):
            service_group_members = []

        rows.append(
            {
                "id": f"servicegroup-{group.id}",
                "tenant_id": group.tenant_id,
                "is_global": group.tenant_id == GLOBAL_TENANT_ID,
                "can_write": can_write_tenant(request.user, group.tenant_id),
                "is_group": True,
                "cells": [
                    "Group",
                    getattr(group, "name", ""),
                    getattr(group, "description", ""),
                    "",
                    "",
                    "",
                    service_group_tags,
                ],
                "expand": [
                    {
                        "label": "Services",
                        "value": [
                            {
                                "row_id": f"service-{member.id}",
                                "name": getattr(member, "name", "") or "",
                            }
                            for member in service_group_members
                        ],
                        "modal_on_dblclick": True,
                    },
                    {
                        "label": "Tags",
                        "value": service_group_tags,
                    },
                ],
            }
        )

    for service in services:
        try:
            service_tags = get_all_tags_from_object(
                actor=request.user,
                tenant_id=int(tenant_id),
                object_type="service",
                object_id=service.id,
            )
        except (ValueError, TimeoutError, OSError):
            service_tags = []

        rows.append(
            {
                "id": f"service-{service.id}",
                "tenant_id": service.tenant_id,
                "is_global": service.tenant_id == GLOBAL_TENANT_ID,
                "can_write": can_write_tenant(request.user, service.tenant_id),
                "is_group": False,
                "cells": [
                    "Service",
                    getattr(service, "name", ""),
                    getattr(service, "description", ""),
                    getattr(service, "protocol", ""),
                    getattr(service, "port_start", "") or "",
                    getattr(service, "port_end", "") or "",
                    service_tags,
                ],
                "expand": [
                    {
                        "label": "Tags",
                        "value": service_tags,
                    },
                ],
            }
        )
    return {
        "headers": headers,
        "rows": rows,
    }


"""
====================================================================
Objects Page: Service Item
====================================================================
"""


# Handles creation of a new service from modal form submission.
@login_required(login_url="login")
def post_service_view(request):
    name = request.POST.get("name", "")
    description = request.POST.get("description", "")
    tenant_id = int(request.session.get("current_tenant_id")) if request.session.get("current_tenant_id") else None
    protocol = request.POST.get("protocol", "")
    port_start = int(request.POST.get("port_start")) if request.POST.get("port_start") else None
    port_end = int(request.POST.get("port_end")) if request.POST.get("port_end") else None
    try:
        created_service = create_service(
            actor=request.user,
            tenant_id=tenant_id,
            name=name,
            description=description,
            protocol=protocol,
            port_start=port_start,
            port_end=port_end,
        )

        submitted_tag_ids = [int(tag_id) for tag_id in request.POST.getlist("tag_ids") if tag_id]

        for tag_id in submitted_tag_ids:
            tag = Tag.objects.get(id=tag_id)
            add_tag_to_object(
                actor=request.user,
                tenant_id=tenant_id,
                tag=tag,
                obj=created_service,
            )

        if request.GET.get("submodal") == "create_item":
            return render_created_membership_item(
                request,
                item=created_service,
                input_name="service_ids",
            )

    except (ValueError, PermissionDenied, IntegrityError, Tag.DoesNotExist) as e:
        return render(
            request,
            "partials/modals/_modal_form.html",
            {
                "modal_object_type": "services",
                "modal_content_partial": "partials/modals/_service_form.html",
                "modal_supports_types": True,
                "modal_type": "item",
                "item_type_editable": False,
                "modal_type_labels": {
                    "item": "Service",
                    "group": "Group",
                },
                "error_message": f"Could not create service: {e}",
            },
            status=400,
        )

    row = {
        "id": f"service-{created_service.id}",
        "cells": [
            "Service",
            created_service.name,
            created_service.description,
            created_service.protocol,
            created_service.port_start or "",
            created_service.port_end or "",
            [],
        ],
        "raw": created_service,
    }

    return render(
        request,
        "partials/objects/_tableRow.html",
        {
            "row": row,
            "headers": ["Type", "Name", "Description", "Protocol", "Port Start", "Port End", "Tags", ""],
            "object_type": "services",
        },
    )


# Handles updating an existing service from modal form submission.
@login_required(login_url="login")
def update_service_view(request, object_id):
    tenant_id = int(request.session.get("current_tenant_id")) if request.session.get("current_tenant_id") else None

    name = request.POST.get("name", "")
    description = request.POST.get("description", "")
    protocol = request.POST.get("protocol", "")
    port_start = request.POST.get("port_start") or None
    port_end = request.POST.get("port_end") or None

    port_start = int(port_start) if port_start is not None else None
    port_end = int(port_end) if port_end is not None else None

    object_data = {
        "name": name,
        "description": description,
        "protocol": protocol,
        "port_start": port_start,
        "port_end": port_end,
    }

    if not tenant_id:
        return render(
            request,
            "partials/_modal.html",
            {
                "modal_title": "Update Service",
                "modal_mode": "update",
                "modal_row_id": f"service-{object_id}",
                "modal_object_type": "services",
                "modal_type": "item",
                "modal_supports_types": False,
                "item_type_editable": False,
                "modal_type_labels": {},
                "modal_content_partial": "partials/modals/_service_form.html",
                "modal_post_url": reverse("update-service-view", args=[object_id]),
                "modal_target": "#modal-container",
                "modal_swap": "innerHTML",
                "modal_submit_handler": None,
                "modal_refresh_url": reverse("objects-services"),
                "object_data": object_data,
                "error_message": "No tenant selected.",
            },
            status=400,
        )

    try:
        update_service(
            actor=request.user,
            tenant_id=tenant_id,
            service_id=object_id,
            name=name,
            description=description,
            protocol=protocol,
            port_start=port_start,
            port_end=port_end,
        )
        submitted_tag_ids = {int(tag_id) for tag_id in request.POST.getlist("tag_ids") if tag_id}

        current_tags = get_all_tags_from_object(
            actor=request.user,
            tenant_id=tenant_id,
            object_id=object_id,
            object_type="service",
        )
        current_tag_ids = {tag.id for tag in current_tags}

        tag_ids_to_add = submitted_tag_ids - current_tag_ids
        tag_ids_to_remove = current_tag_ids - submitted_tag_ids

        obj = get_object_by_type_and_id(
            actor=request.user,
            tenant_id=tenant_id,
            object_type="service",
            object_id=object_id,
        )

        for tag_id in tag_ids_to_add:
            tag = Tag.objects.get(id=tag_id)
            add_tag_to_object(
                actor=request.user,
                tenant_id=tenant_id,
                tag=tag,
                obj=obj,
            )

        for tag_id in tag_ids_to_remove:
            remove_tag_from_object(
                actor=request.user,
                tenant_id=tenant_id,
                object_id=object_id,
                object_type="service",
                tag_id=tag_id,
            )

    except (ValueError, TimeoutError, OSError) as e:
        return render(
            request,
            "partials/_modal.html",
            {
                "modal_title": "Update Service",
                "modal_mode": "update",
                "modal_row_id": f"service-{object_id}",
                "modal_object_type": "services",
                "modal_type": "item",
                "modal_supports_types": False,
                "item_type_editable": False,
                "modal_type_labels": {},
                "modal_content_partial": "partials/modals/_service_form.html",
                "modal_post_url": reverse("update-service-view", args=[object_id]),
                "modal_target": "#modal-container",
                "modal_swap": "innerHTML",
                "modal_submit_handler": None,
                "modal_refresh_url": reverse("objects-services"),
                "object_data": object_data,
                "error_message": f"Could not update service: {e}",
            },
            status=400,
        )

    return HttpResponse(status=204)


# Handles deletion of a service from the backend.
@login_required(login_url="login")
def delete_service_view(request, object_id):
    tenant_id = int(request.session.get("current_tenant_id")) if request.session.get("current_tenant_id") else None

    if not tenant_id:
        return HttpResponse("No tenant selected.", status=400)

    try:
        delete_service(
            actor=request.user,
            tenant_id=tenant_id,
            service_id=object_id,
        )
    except (ValueError, TimeoutError, OSError) as e:
        return HttpResponse(f"Could not delete service: {e}", status=400)

    return HttpResponse(status=204)
