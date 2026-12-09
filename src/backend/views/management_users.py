from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from django.urls import reverse

from backend.objects.tenant_objects.tenant import Tenant
from backend.objects.tenant_objects.tenant_user_member import TenantUserMember
from backend.utils.logger import set_up_logger
from backend.views.management_helpers import get_management_toolbar_context
from constants import GLOBAL_TENANT_ID

logger = set_up_logger(__name__)


@login_required(login_url="login")
def get_management_users(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Forbidden")

    request.session["active_page"] = "management"
    request.session["management_active_tool"] = "users"
    object_type = "users"

    return render(
        request,
        "partials/_page_content.html",
        {
            "title": "User management",
            "object_type": object_type,
            "table_data": get_users_view(request),
            **get_management_toolbar_context("users", add_button_label="Create User"),
        },
    )


def get_users_view(request):
    headers = ["Username", "Last login", "Date joined", ""]
    rows = []

    for user in User.objects.all().order_by("username"):
        is_tenant_admin = (
            TenantUserMember.objects.filter(
                user=user,
                role=TenantUserMember.TenantRole.ADMIN,
            )
            .exclude(tenant_id=GLOBAL_TENANT_ID)
            .exists()
        )

        rows.append(
            {
                "id": user.id,
                "row_id": f"user-{user.id}",
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "is_superuser": user.is_superuser,
                "is_tenant_admin": is_tenant_admin,
                "last_login": user.last_login,
                "date_joined": user.date_joined,
            }
        )

    return {
        "headers": headers,
        "rows": rows,
    }


def get_user_modal_context(object_data=None, selected_permissions=None, error_message=None):
    return {
        "modal_title": "Create User",
        "modal_mode": "add",
        "modal_object_type": "users",
        "modal_type": None,
        "modal_supports_types": False,
        "item_type_editable": False,
        "modal_type_labels": {},
        "modal_content_partial": "partials/management/_user_form.html",
        "modal_post_url": reverse("post-user-view"),
        "modal_target": "#management-content",
        "modal_swap": "innerHTML",
        "modal_refresh_url": reverse("management-users"),
        "object_data": object_data or {},
        "tenant_options": [
            {"id": tenant.id, "name": tenant.tenant_name}
            for tenant in Tenant.objects.exclude(id=GLOBAL_TENANT_ID).order_by("tenant_name")
        ],
        "selected_permissions": selected_permissions or [],
        "selected_group_ids": [],
        "selected_address_ids": [],
        "selected_service_ids": [],
        "error_message": error_message,
    }


@login_required(login_url="login")
@transaction.atomic
def post_user_view(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Forbidden")

    username = request.POST.get("username", "").strip()
    first_name = request.POST.get("first_name", "").strip()
    last_name = request.POST.get("last_name", "").strip()
    email = request.POST.get("email", "").strip()
    password = request.POST.get("password", "")
    tenant_id = request.POST.get("tenant_id", "").strip()
    is_superuser = request.POST.get("is_superuser") == "on"
    is_tenant_admin = request.POST.get("is_tenant_admin") == "on"

    object_data = {
        "username": username,
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "tenant_id": tenant_id,
        "is_superuser": is_superuser,
        "is_tenant_admin": is_tenant_admin,
    }

    if not username:
        return render(
            request,
            "partials/_modal.html",
            get_user_modal_context(
                object_data=object_data,
                error_message="Username is required.",
            ),
            status=400,
        )

    if not password:
        return render(
            request,
            "partials/_modal.html",
            get_user_modal_context(
                object_data=object_data,
                error_message="Password is required.",
            ),
            status=400,
        )

    if not is_superuser and not tenant_id:
        return render(
            request,
            "partials/_modal.html",
            get_user_modal_context(
                object_data=object_data,
                error_message="Tenant is required for non-superusers.",
            ),
            status=400,
        )

    if User.objects.filter(username=username).exists():
        return render(
            request,
            "partials/_modal.html",
            get_user_modal_context(
                object_data=object_data,
                error_message=f"User with username '{username}' already exists.",
            ),
            status=400,
        )

    try:
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
        )
        user.first_name = first_name
        user.last_name = last_name
        user.is_superuser = is_superuser
        user.save()

        global_role = TenantUserMember.TenantRole.ADMIN if is_superuser else TenantUserMember.TenantRole.MEMBER

        TenantUserMember.objects.get_or_create(
            user=user,
            tenant_id=GLOBAL_TENANT_ID,
            defaults={"role": global_role},
        )

        if not is_superuser and tenant_id:
            tenant_role = TenantUserMember.TenantRole.ADMIN if is_tenant_admin else TenantUserMember.TenantRole.MEMBER

            TenantUserMember.objects.get_or_create(
                user=user,
                tenant_id=int(tenant_id),
                defaults={"role": tenant_role},
            )

        logger.info(f"User created: {user.username}")

    except (ValueError, TimeoutError, OSError) as e:
        return render(
            request,
            "partials/_modal.html",
            get_user_modal_context(
                object_data=object_data,
                error_message=f"Could not create user: {e}",
            ),
            status=400,
        )

    request.session["active_page"] = "management"
    request.session["management_active_tool"] = "users"

    return render(
        request,
        "partials/_page_content.html",
        {
            "title": "User management",
            "object_type": "users",
            "table_data": get_users_view(request),
            **get_management_toolbar_context("users", add_button_label="Create User"),
        },
    )


@login_required(login_url="login")
@transaction.atomic
def update_user_view(request, object_id):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Forbidden")

    user = User.objects.filter(id=object_id).first()
    if not user:
        return HttpResponse("User not found.", status=404)

    username = request.POST.get("username", "").strip()
    first_name = request.POST.get("first_name", "").strip()
    last_name = request.POST.get("last_name", "").strip()
    email = request.POST.get("email", "").strip()
    tenant_id = request.POST.get("tenant_id", "").strip()
    is_superuser = request.POST.get("is_superuser") == "on"
    is_tenant_admin = request.POST.get("is_tenant_admin") == "on"

    try:
        user.username = username
        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.is_superuser = is_superuser

        user.save()

        global_membership = TenantUserMember.objects.filter(user=user, tenant_id=GLOBAL_TENANT_ID).first()
        if global_membership:
            global_membership.role = (
                TenantUserMember.TenantRole.ADMIN if is_superuser else TenantUserMember.TenantRole.MEMBER
            )
            global_membership.save()

        TenantUserMember.objects.filter(user=user).exclude(tenant_id=GLOBAL_TENANT_ID).delete()

        if not is_superuser and tenant_id:
            tenant_role = TenantUserMember.TenantRole.ADMIN if is_tenant_admin else TenantUserMember.TenantRole.MEMBER

            TenantUserMember.objects.get_or_create(
                user=user,
                tenant_id=int(tenant_id),
                defaults={"role": tenant_role},
            )

            membership = TenantUserMember.objects.filter(user=user, tenant_id=int(tenant_id)).first()
            if membership:
                membership.role = tenant_role
                membership.save()

    except (ValueError, TimeoutError, OSError) as e:
        return HttpResponse(f"Could not update user: {e}", status=400)

    return HttpResponse(status=204)


@login_required(login_url="login")
@transaction.atomic
def delete_user_view(request, object_id):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Forbidden")

    user = User.objects.filter(id=object_id).first()
    if not user:
        return HttpResponse("User not found.", status=404)

    if user.id == request.user.id:
        return HttpResponse("You cannot delete your own user.", status=400)

    if user.is_superuser and User.objects.filter(is_superuser=True).count() <= 1:
        return HttpResponse("You cannot delete the last superuser.", status=400)

    try:
        TenantUserMember.objects.filter(user=user).delete()
        user.delete()
    except (ValueError, TimeoutError, OSError) as e:
        return HttpResponse(f"Could not delete user: {e}", status=400)

    return HttpResponse(status=204)
