import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from backend.objects.tenant_objects.tenant import Tenant


@pytest.mark.django_db
def test_login():
    User = get_user_model()
    User.objects.create_user(username="admin", password="change-me")

    client = Client()
    response = client.post(
        "/api/login",
        {"username": "admin", "password": "change-me"},
        content_type="application/json",
    )

    assert response.status_code == 200
    assert "sessionid" in response.cookies


@pytest.mark.django_db
def test_who_am_i(authenticated_client_with_tenant):
    client = authenticated_client_with_tenant
    response = client.get("/api/who_am_i")

    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "admin"
    assert "current_tenant_id" in data


@pytest.mark.django_db
def test_logout(authenticated_client_with_tenant):
    client = authenticated_client_with_tenant

    response = client.post("/api/logout")
    assert response.status_code == 200

    who_am_i_response = client.get("/api/who_am_i")
    assert who_am_i_response.status_code == 200
    assert not who_am_i_response.json()["authenticated"]


@pytest.mark.django_db
def test__api_get_users(global_authenticated_client):
    client = global_authenticated_client

    response = client.get("/api/get_users")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert data["status"] == "success"
    assert isinstance(data["users"], list)
    for member in data["users"]:
        assert "username" in member
        assert "email" in member


@pytest.mark.django_db
def test_create_user(global_authenticated_client, get_testing_tenant_id):
    client = global_authenticated_client

    response = client.post(
        "/api/create_user",
        {
            "username": "newuser",
            "email": "newuser@example.com",
            "password": "password123",
            "permissions": [],
            "tenant_id": get_testing_tenant_id,
        },
        content_type="application/json",
    )
    assert response.status_code == 200
    check = client.get("/api/get_users")
    assert check.status_code == 200
    data = check.json()
    assert any(member["username"] == "newuser" for member in data["users"])


@pytest.mark.django_db
def test_delete_user(global_authenticated_client, get_testing_tenant_id):
    client = global_authenticated_client

    # Create a new user to delete
    response = client.post(
        "/api/create_user",
        {
            "username": "tobedeleted",
            "email": "tobedeleted@example.com",
            "password": "password123",
            "permissions": [],
            "tenant_id": get_testing_tenant_id,
        },
        content_type="application/json",
    )
    assert response.status_code == 200

    # Delete the user

    user_id = get_user_model().objects.get(username="tobedeleted").id

    response = client.delete(f"/api/delete_user?user_id={user_id}")
    assert response.status_code == 200

    # Verify the user is deleted
    check = client.get("/api/get_users")
    assert check.status_code == 200
    data = check.json()
    assert not any(member["username"] == "tobedeleted" for member in data["users"])


@pytest.mark.django_db
def test_set_current_tenant(global_authenticated_client):
    client = global_authenticated_client

    response = client.post(
        "/api/create_tenant",
        {"name": "New Tenant"},
        content_type="application/json",
    )
    assert response.status_code == 200

    new_tenant = Tenant.objects.get(tenant_name="New Tenant")

    response = client.get(f"/api/set_tenant?tenant_id={new_tenant.id}")
    assert response.status_code == 200

    who_am_i_response = client.get("/api/who_am_i")
    assert who_am_i_response.status_code == 200

    data = who_am_i_response.json()
    assert data["current_tenant_id"] == str(new_tenant.id)


@pytest.mark.django_db
def test_set_current_tenant_invalid(authenticated_client_with_tenant):
    client = authenticated_client_with_tenant

    response = client.get("/api/set_tenant?tenant_id=9999")
    assert response.status_code == 404


@pytest.mark.django_db
def test_set_tenant_refuses_a_tenant_the_user_is_not_a_member_of(
    authenticated_client_with_tenant, create_testing_tenant
):
    other_tenant = Tenant.objects.create(tenant_name="Not my tenant")

    response = authenticated_client_with_tenant.get(f"/api/set_tenant?tenant_id={other_tenant.id}")
    assert response.status_code == 403
    assert authenticated_client_with_tenant.session["current_tenant_id"] == str(create_testing_tenant.id)


@pytest.mark.django_db
def test_tenant_dropdown_refuses_a_tenant_the_user_is_not_a_member_of(
    authenticated_client_with_tenant, create_testing_tenant
):
    other_tenant = Tenant.objects.create(tenant_name="Not my tenant")

    response = authenticated_client_with_tenant.post("/set-tenant/", {"tenant_id": other_tenant.id})
    assert response.status_code == 403
    assert authenticated_client_with_tenant.session["current_tenant_id"] == str(create_testing_tenant.id)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "url", "payload"),
    [
        ("get", "/api/get_users", None),
        (
            "post",
            "/api/create_user",
            {"username": "u", "email": "u@example.com", "password": "p", "permissions": [], "tenant_id": 1},
        ),
        ("delete", "/api/delete_user?user_id=1", None),
        ("post", "/api/add_tenant_privileges_to_user", {"tenant_id": "1", "user_id": "1", "role": "member"}),
        ("post", "/api/create_tenant", {"name": "Refused tenant"}),
        ("get", "/api/list_tenants", None),
    ],
)
def test_superadmin_endpoints_refuse_a_tenant_admin(authenticated_client_with_tenant, method, url, payload):
    request = getattr(authenticated_client_with_tenant, method)
    response = request(url, payload, content_type="application/json") if payload else request(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_add_tenant_privileges_to_user(global_authenticated_client, get_testing_tenant_id):
    client = global_authenticated_client

    # Create a new user
    response = client.post(
        "/api/create_user",
        {
            "username": "privilegeduser",
            "email": "example@example.com",
            "password": "password123",
            "permissions": [],
            "tenant_id": get_testing_tenant_id,
        },
        content_type="application/json",
    )
    assert response.status_code == 200

    client.post(
        "/api/add_tenant_privileges_to_user",
        {"tenant_id": str(get_testing_tenant_id), "user_id": response.json()["user_id"], "role": "member"},
        content_type="application/json",
    )
