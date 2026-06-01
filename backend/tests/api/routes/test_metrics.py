from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Role
from tests.utils.user import auth_headers_for, create_user_with_role


def test_metrics_shape(client: TestClient, db: Session) -> None:
    admin = create_user_with_role(db, Role.admin)
    headers = auth_headers_for(client, admin.email)
    r = client.get(f"{settings.API_V1_STR}/metrics/", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert {"total_users", "users_by_role", "total_items", "items_last_7_days"} <= set(body)
    assert isinstance(body["users_by_role"], dict)
    assert body["total_users"] >= 1
