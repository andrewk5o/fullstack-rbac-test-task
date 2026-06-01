from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter
from sqlmodel import SQLModel, col, func, select

from app.api.deps import RequireManagerOrUp, SessionDep
from app.models import Item, Role, User

router = APIRouter(prefix="/metrics", tags=["metrics"])


class MetricsPublic(SQLModel):
    total_users: int
    users_by_role: dict[Role, int]
    total_items: int
    items_last_7_days: int


@router.get("/", response_model=MetricsPublic)
def read_metrics(session: SessionDep, _: RequireManagerOrUp) -> Any:
    total_users = session.exec(select(func.count()).select_from(User)).one()
    by_role_rows = session.exec(
        select(User.role, func.count()).group_by(User.role)
    ).all()
    users_by_role: dict[Role, int] = {role: 0 for role in Role}
    for role, n in by_role_rows:
        users_by_role[Role(role)] = n

    total_items = session.exec(select(func.count()).select_from(Item)).one()
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    items_last_7_days = session.exec(
        select(func.count()).select_from(Item).where(col(Item.created_at) >= cutoff)
    ).one()

    return MetricsPublic(
        total_users=total_users,
        users_by_role=users_by_role,
        total_items=total_items,
        items_last_7_days=items_last_7_days,
    )
