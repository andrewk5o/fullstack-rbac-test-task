import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Role
from tests.utils.user import auth_headers_for, create_user_with_role


def _path(p: str) -> str:
    return f"{settings.API_V1_STR}{p}"


CASES: list[tuple[str, str, Role, int]] = [
    ("GET",  "/users/",   Role.admin,   200),
    ("GET",  "/users/",   Role.manager, 200),
    ("GET",  "/users/",   Role.member,  403),
    ("POST", "/users/",   Role.admin,   200),
    ("POST", "/users/",   Role.manager, 403),
    ("POST", "/users/",   Role.member,  403),
    ("GET",  "/metrics/", Role.admin,   200),
    ("GET",  "/metrics/", Role.manager, 200),
    ("GET",  "/metrics/", Role.member,  403),
    ("GET",  "/users/me", Role.admin,   200),
    ("GET",  "/users/me", Role.manager, 200),
    ("GET",  "/users/me", Role.member,  200),
]


@pytest.mark.parametrize("method,path,role,expected", CASES)
def test_role_access(
    client: TestClient, db: Session, method: str, path: str, role: Role, expected: int
) -> None:
    user = create_user_with_role(db, role)
    headers = auth_headers_for(client, user.email)
    body = None
    if method == "POST":
        body = {
            "email": f"new-{uuid.uuid4().hex[:8]}@example.com",
            "password": "changethis123",
            "role": "member",
        }
    r = client.request(method, _path(path), headers=headers, json=body)
    assert r.status_code == expected, r.text


def test_unauthenticated_returns_401(client: TestClient) -> None:
    # /users/ requires authentication — a missing token must produce 401 (not 403).
    # FastAPI's OAuth2PasswordBearer raises HTTP 401 when no token is present.
    r = client.get(_path("/users/"))
    assert r.status_code == 401


def test_signup_cannot_self_elevate(client: TestClient, db: Session) -> None:
    """Two layers of protection: UserRegister has no `role` field (Pydantic
    drops it), and register_user explicitly overwrites role=member. We exercise
    the public endpoint and assert the response shape; the parametrized matrix
    above covers the corresponding admin-only path (POST /users/) so a member
    has no enforced way to set role on themselves."""
    email = f"selfreg-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        _path("/users/signup"),
        json={"email": email, "password": "changethis123", "role": "admin"},
    )
    assert r.status_code == 200
    assert r.json()["role"] == "member"


def test_member_cannot_create_user_with_admin_role(
    client: TestClient, db: Session
) -> None:
    """Belt-and-braces against the alternative elevation path: a member trying
    POST /users/ with role=admin must hit the role gate (403), not the body."""
    member = create_user_with_role(db, Role.member)
    headers = auth_headers_for(client, member.email)
    r = client.post(
        _path("/users/"),
        headers=headers,
        json={
            "email": f"created-{uuid.uuid4().hex[:8]}@example.com",
            "password": "changethis123",
            "role": "admin",
        },
    )
    assert r.status_code == 403


def test_admin_can_update_user_role(client: TestClient, db: Session) -> None:
    """PATCH /users/{id} is admin-only and must accept a role change."""
    admin = create_user_with_role(db, Role.admin)
    target = create_user_with_role(db, Role.member)
    headers = auth_headers_for(client, admin.email)
    r = client.patch(
        _path(f"/users/{target.id}"),
        headers=headers,
        json={"role": "manager"},
    )
    assert r.status_code == 200
    assert r.json()["role"] == "manager"


def test_member_can_read_self_but_not_others(
    client: TestClient, db: Session
) -> None:
    me = create_user_with_role(db, Role.member)
    other = create_user_with_role(db, Role.member)
    headers = auth_headers_for(client, me.email)
    assert client.get(_path(f"/users/{me.id}"), headers=headers).status_code == 200
    assert (
        client.get(_path(f"/users/{other.id}"), headers=headers).status_code == 403
    )


def test_permissions_matrix_is_well_formed() -> None:
    """The PERMISSIONS dict is the source of truth; smoke-test its shape."""
    from app.api import deps

    for perm, roles in deps.PERMISSIONS.items():
        assert roles, f"{perm} has no allowed roles"
        for r in roles:
            assert isinstance(r, Role)
