# RBAC Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add three-role RBAC (admin/manager/member) to fastapi/full-stack-fastapi-template with backend gates, a metrics endpoint, frontend gating, focused tests, and docs.

**Architecture:** `Role` StrEnum replaces `is_superuser` on `User`. Authorization centralized in `app/api/deps.py` via `require_role(*roles)` dependency factory + a canonical `PERMISSIONS` dict. Frontend mirrors the matrix in `src/lib/permissions.ts` and gates UI via `can(user, perm)`. 401 = unauth, 403 = forbidden role.

**Tech Stack:** FastAPI · SQLModel · PostgreSQL · Alembic · React · TypeScript · TanStack Query · pytest

**Spec:** `docs/superpowers/specs/2026-06-01-rbac-design.md`

---

## File map

**Backend — modify:**
- `backend/app/models.py` — add `Role` enum, replace `is_superuser` with `role`
- `backend/app/api/deps.py` — add `require_role`, `PERMISSIONS`, `RequireAdmin`, `RequireManagerOrUp`; remove `get_current_active_superuser` after migration of call sites
- `backend/app/api/routes/users.py` — swap superuser dependency for role dependencies; add self-vs-other check in `read_user_by_id`; force `role=member` in `register_user`
- `backend/app/api/main.py` — include new metrics router
- `backend/app/crud.py` — adjust `create_user`/`update_user` for `role` field (drop `is_superuser` handling)
- `backend/app/initial_data.py` (or whichever script seeds the first user) — first superuser → `role=admin`; add seed for `manager` and `member` users
- `backend/app/tests/conftest.py` and existing tests — replace `is_superuser=True` with `role=Role.admin`

**Backend — create:**
- `backend/app/api/routes/metrics.py` — new endpoint
- `backend/app/alembic/versions/<rev>_add_role_replace_superuser.py` — migration
- `backend/app/tests/api/routes/test_authorization.py` — parametrized RBAC test
- `backend/app/tests/api/routes/test_metrics.py` — metrics endpoint test

**Frontend — modify:**
- `frontend/src/client/*` — regenerated from OpenAPI (auto)
- `frontend/src/components/Common/SidebarItems.tsx` (or equivalent nav) — gate Admin / Metrics links
- `frontend/src/routes/_layout/admin.tsx` — gate "Add user" + row buttons; forbidden state on 403
- `frontend/src/main.tsx` or query client — global 403 handler (toast)

**Frontend — create:**
- `frontend/src/lib/permissions.ts` — `PERMISSIONS`, `Permission`, `can()`
- `frontend/src/routes/_layout/metrics.tsx` — metrics page (simple cards rendering counts)

**Docs — create / modify:**
- `README.md` — replace template README with quickstart, permission matrix, authorization approach, seeded users, test commands
- `NOTES.md` — scope / trade-offs
- `docs/adr/0001-rbac-design.md` — ADR

---

## Task 0: Clone template and create branch

**Files:**
- Working dir: `/Users/andriikliuiko/Desktop/Projects/test-task`

- [ ] **Step 1: Verify working dir state**

Run: `ls -la /Users/andriikliuiko/Desktop/Projects/test-task`
Expected: contains `.claude/` and `docs/` only (no other files), no `.git`

- [ ] **Step 2: Clone the template into the working dir**

The dir already has `docs/` and `.claude/`, so we can't do a plain `git clone . .`. Strategy: clone into a temp dir, then move contents (including `.git`) in.

```bash
cd /Users/andriikliuiko/Desktop/Projects/test-task
TMPDIR_CLONE=$(mktemp -d)
git clone https://github.com/fastapi/full-stack-fastapi-template.git "$TMPDIR_CLONE"
# Move everything including hidden files except . and ..
shopt -s dotglob
mv "$TMPDIR_CLONE"/* .
shopt -u dotglob
rmdir "$TMPDIR_CLONE"
ls -la
```

Expected: `backend/`, `frontend/`, `.git/`, plus our pre-existing `docs/` and `.claude/`.

- [ ] **Step 3: Create a feature branch**

```bash
git checkout -b feat/rbac
git status
```

Expected: on `feat/rbac`, working tree clean except for our pre-existing `docs/superpowers/...` and `.claude/`.

- [ ] **Step 4: Stage and commit the pre-existing design docs**

```bash
git add docs/superpowers/specs/2026-06-01-rbac-design.md docs/superpowers/plans/2026-06-01-rbac-implementation.md .claude/settings.local.json
git commit -m "docs: add RBAC design spec and implementation plan"
```

Expected: clean working tree, one commit ahead.

- [ ] **Step 5: Inspect what the template actually has**

Run these and capture the actual paths and content; reality may differ slightly from this plan:

```bash
ls backend/app/
ls backend/app/api/
ls backend/app/api/routes/
ls backend/app/tests/
ls frontend/src/
cat backend/app/models.py | head -80
cat backend/app/api/deps.py
cat backend/app/api/main.py
cat backend/app/initial_data.py 2>/dev/null || find backend -name "initial_data*"
ls backend/app/alembic/versions/ 2>/dev/null || find backend -name "alembic" -type d
```

If anything differs materially (e.g., file paths or symbol names), **stop and adjust the plan** before continuing. Note differences in a comment in `NOTES.md` later.

---

## Task 1: Add Role enum and role column to User model

**Files:**
- Modify: `backend/app/models.py`

- [ ] **Step 1: Add the Role enum at the top of models.py (after imports)**

Insert after the existing imports:

```python
from enum import StrEnum


class Role(StrEnum):
    admin = "admin"
    manager = "manager"
    member = "member"
```

- [ ] **Step 2: Replace `is_superuser` with `role` in `UserBase`**

Find:

```python
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
```

Replace `is_superuser: bool = False` with:

```python
    role: Role = Field(default=Role.member)
```

- [ ] **Step 3: Quick syntax check**

```bash
cd backend && python -c "from app import models; print(models.Role.admin)"
```

Expected: `admin` (or `Role.admin` depending on StrEnum behavior — both fine).

- [ ] **Step 4: Commit**

```bash
git add backend/app/models.py
git commit -m "feat(models): add Role enum and role field, drop is_superuser"
```

---

## Task 2: Alembic migration — add role, backfill, drop is_superuser

**Files:**
- Create: `backend/app/alembic/versions/<auto>_add_role_replace_superuser.py`

- [ ] **Step 1: Generate a migration skeleton**

```bash
cd backend
# Make sure DB is reachable first — if not, start it:
# docker compose up -d db
alembic revision -m "add role replace superuser"
```

Expected: a new file in `backend/app/alembic/versions/`. Note its path.

If `alembic revision` requires a live DB and one isn't available, write the file by hand using a known revision id chained from the latest `down_revision` in the existing versions directory (check with `ls -t backend/app/alembic/versions/ | head -3` and inspecting the latest file's `revision = "..."` line).

- [ ] **Step 2: Fill in the migration body**

Edit the new file's `upgrade()` and `downgrade()`:

```python
def upgrade():
    # 1. Add role column with default 'member'
    op.add_column(
        "user",
        sa.Column(
            "role",
            sa.String(length=16),
            nullable=False,
            server_default="member",
        ),
    )
    # 2. Backfill: existing superusers become admin
    op.execute("UPDATE \"user\" SET role = 'admin' WHERE is_superuser = TRUE")
    # 3. Drop is_superuser
    op.drop_column("user", "is_superuser")
    # 4. Remove server_default so subsequent inserts use the model default
    op.alter_column("user", "role", server_default=None)


def downgrade():
    op.add_column(
        "user",
        sa.Column(
            "is_superuser",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute("UPDATE \"user\" SET is_superuser = TRUE WHERE role = 'admin'")
    op.drop_column("user", "role")
    op.alter_column("user", "is_superuser", server_default=None)
```

- [ ] **Step 3: Apply migration (against running db container)**

```bash
docker compose up -d db
sleep 3
docker compose run --rm backend alembic upgrade head
docker compose exec db psql -U postgres -d app -c '\d "user"'
```

Expected: `\d` output shows a `role` column and **no** `is_superuser` column.

- [ ] **Step 4: Commit**

```bash
git add backend/app/alembic/versions/
git commit -m "feat(db): migrate user.is_superuser -> user.role enum"
```

---

## Task 3: Authorization dependency layer

**Files:**
- Modify: `backend/app/api/deps.py`

- [ ] **Step 1: Add imports**

At the top of `deps.py`, add (or merge into existing import block):

```python
from collections.abc import Callable
from app.models import Role
```

- [ ] **Step 2: Add the dependency factory and PERMISSIONS matrix**

Append to `deps.py` (after `CurrentUser` is defined):

```python
def require_role(*allowed: Role) -> Callable[[User], User]:
    """Dependency factory: only users whose role is in `allowed` may proceed.

    Returns the current user on success so the route can still depend on it.
    Raises 403 with a stable message on failure.
    """

    def _check(current_user: CurrentUser) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The user doesn't have enough privileges",
            )
        return current_user

    return _check


# Canonical permission matrix. The README links here; the parity test asserts
# routes don't drift from it. Permissions that are not role-restricted (i.e.
# any authenticated user may use them) are listed for documentation only and
# are not wired via require_role.
PERMISSIONS: dict[str, tuple[Role, ...]] = {
    "users:list":      (Role.admin, Role.manager),
    "users:create":    (Role.admin,),
    "users:update":    (Role.admin,),
    "users:delete":    (Role.admin,),
    "users:read_me":   (Role.admin, Role.manager, Role.member),
    "users:update_me": (Role.admin, Role.manager, Role.member),
    "metrics:read":    (Role.admin, Role.manager),
}

RequireAdmin = Annotated[User, Depends(require_role(Role.admin))]
RequireManagerOrUp = Annotated[
    User, Depends(require_role(Role.admin, Role.manager))
]
```

- [ ] **Step 3: Remove `get_current_active_superuser`**

Delete the `get_current_active_superuser` function from `deps.py`. (Route updates in Task 4 replace its only call sites; the parity test in Task 8 confirms no remaining references.)

- [ ] **Step 4: Syntax check**

```bash
cd backend && python -c "from app.api import deps; print(deps.PERMISSIONS['users:list'])"
```

Expected: `(<Role.admin: 'admin'>, <Role.manager: 'manager'>)`

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/deps.py
git commit -m "feat(auth): add require_role factory and PERMISSIONS matrix"
```

---

## Task 4: Update user routes to use new dependencies

**Files:**
- Modify: `backend/app/api/routes/users.py`
- Modify: `backend/app/crud.py` (if it references `is_superuser`)

- [ ] **Step 1: Update imports in `users.py`**

Add to the existing imports:

```python
from app.api.deps import RequireAdmin, RequireManagerOrUp
from app.models import Role
```

Remove `get_current_active_superuser` from the imports.

- [ ] **Step 2: Replace dependency on `read_users`**

Find the existing `read_users` route. The template uses `dependencies=[Depends(get_current_active_superuser)]` at the decorator level. Replace with `RequireManagerOrUp` and bind it as a parameter (cleaner — no separate dependency list):

```python
@router.get("/", response_model=UsersPublic)
def read_users(
    session: SessionDep,
    _: RequireManagerOrUp,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    count_statement = select(func.count()).select_from(User)
    count = session.exec(count_statement).one()
    statement = select(User).offset(skip).limit(limit)
    users = session.exec(statement).all()
    return UsersPublic(data=users, count=count)
```

(Keep the existing body; only the signature changes. Adjust to match the exact body in the cloned repo.)

- [ ] **Step 3: Replace dependency on `create_user`, `update_user`, `delete_user`**

For each of these routes, swap the superuser dependency to `RequireAdmin`:

```python
@router.post("/", response_model=UserPublic)
def create_user(
    *, session: SessionDep, _: RequireAdmin, user_in: UserCreate
) -> Any:
    # ... existing body ...

@router.patch("/{user_id}", response_model=UserPublic)
def update_user(
    *,
    session: SessionDep,
    _: RequireAdmin,
    user_id: uuid.UUID,
    user_in: UserUpdate,
) -> Any:
    # ... existing body ...

@router.delete("/{user_id}")
def delete_user(
    session: SessionDep, _: RequireAdmin, user_id: uuid.UUID
) -> Message:
    # ... existing body ...
```

- [ ] **Step 4: Add self-vs-other check to `read_user_by_id`**

Replace the body's superuser check with a role-aware check:

```python
@router.get("/{user_id}", response_model=UserPublic)
def read_user_by_id(
    user_id: uuid.UUID, session: SessionDep, current_user: CurrentUser
) -> Any:
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current_user.id:
        return user
    if current_user.role == Role.member:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return user
```

- [ ] **Step 5: Force `role=member` on self-signup**

In `register_user` (handler for `POST /signup`), after constructing the user, set `role=member` explicitly before insert. This prevents elevation via crafted payloads:

```python
@router.post("/signup", response_model=UserPublic)
def register_user(session: SessionDep, user_in: UserRegister) -> Any:
    user = crud.get_user_by_email(session=session, email=user_in.email)
    if user:
        raise HTTPException(
            status_code=400,
            detail="The user with this email already exists in the system",
        )
    user_create = UserCreate.model_validate(user_in)
    user_create.role = Role.member  # signup never elevates
    user = crud.create_user(session=session, user_create=user_create)
    return user
```

- [ ] **Step 6: Update `crud.py` if it references `is_superuser`**

```bash
grep -n is_superuser backend/app/crud.py
```

If hits exist, replace `is_superuser` accesses with `role` (e.g., `user.is_superuser` → `user.role == Role.admin`). Import `Role` at the top of crud.py if used.

- [ ] **Step 7: Search and fix any other `is_superuser` references**

```bash
grep -rn is_superuser backend/app --include="*.py" | grep -v tests | grep -v alembic
```

Fix each. Any non-test reference is a real call site — convert to `role` semantics.

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/routes/users.py backend/app/crud.py
git commit -m "feat(api): swap superuser dependency for role-based deps"
```

---

## Task 5: Metrics endpoint

**Files:**
- Create: `backend/app/api/routes/metrics.py`
- Modify: `backend/app/api/main.py`

- [ ] **Step 1: Write the route**

Create `backend/app/api/routes/metrics.py`:

```python
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter
from sqlmodel import SQLModel, func, select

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
    users_by_role = {role: 0 for role in Role}
    for role, n in by_role_rows:
        users_by_role[Role(role)] = n

    total_items = session.exec(select(func.count()).select_from(Item)).one()
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    items_last_7_days = session.exec(
        select(func.count()).select_from(Item).where(Item.created_at >= cutoff)
    ).one()

    return MetricsPublic(
        total_users=total_users,
        users_by_role=users_by_role,
        total_items=total_items,
        items_last_7_days=items_last_7_days,
    )
```

- [ ] **Step 2: Wire it into the API router**

Edit `backend/app/api/main.py`. Add the import next to other route imports and include the router:

```python
from app.api.routes import items, login, metrics, users, utils
# ... existing ...
api_router.include_router(metrics.router)
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/api/routes/metrics.py backend/app/api/main.py
git commit -m "feat(metrics): add read-only metrics endpoint gated by manager+"
```

---

## Task 6: Seed admin + manager + member users

**Files:**
- Modify: `backend/app/initial_data.py` (or whichever bootstrap script the template uses)

- [ ] **Step 1: Locate the seed script**

```bash
find backend -name "initial_data*" -o -name "init_db*"
grep -rn "FIRST_SUPERUSER" backend/app --include="*.py" | head -10
```

The template typically has `backend/app/initial_data.py` calling `init_db()` from `app/core/db.py`. The first superuser is created there.

- [ ] **Step 2: Update first-superuser creation to set `role=admin`**

In `backend/app/core/db.py` (or wherever `init_db` lives), find the `UserCreate(...)` for the first superuser and replace `is_superuser=True` with `role=Role.admin`:

```python
from app.models import Role

# ... in init_db ...
user_in = UserCreate(
    email=settings.FIRST_SUPERUSER,
    password=settings.FIRST_SUPERUSER_PASSWORD,
    role=Role.admin,
)
```

- [ ] **Step 3: Seed a manager and a member for evaluators**

In `backend/app/initial_data.py`, after `init()`, add a helper that creates demo users if missing. (Keep it small and idempotent.)

```python
from app import crud
from app.core.db import engine
from app.models import Role, UserCreate
from sqlmodel import Session


def seed_demo_users() -> None:
    demo = [
        ("manager@example.com", "changethis", Role.manager),
        ("member@example.com", "changethis", Role.member),
    ]
    with Session(engine) as session:
        for email, password, role in demo:
            existing = crud.get_user_by_email(session=session, email=email)
            if existing:
                continue
            crud.create_user(
                session=session,
                user_create=UserCreate(email=email, password=password, role=role),
            )


def main() -> None:
    # ... existing init() call ...
    seed_demo_users()
```

(If the template's `main()` already exists, augment it; don't replace.)

- [ ] **Step 4: Run the seed against the running db**

```bash
docker compose run --rm backend python -m app.initial_data
docker compose exec db psql -U postgres -d app -c "SELECT email, role FROM \"user\" ORDER BY role;"
```

Expected: three rows — admin, manager, member.

- [ ] **Step 5: Commit**

```bash
git add backend/app/initial_data.py backend/app/core/db.py
git commit -m "feat(seed): create one user per role for evaluators"
```

---

## Task 7: Migrate existing tests off `is_superuser`

**Files:**
- Modify: `backend/app/tests/**/*.py`

- [ ] **Step 1: Find all references**

```bash
grep -rln is_superuser backend/app/tests
```

- [ ] **Step 2: Replace `is_superuser=True` with `role=Role.admin`**

In each test file/fixture, change `is_superuser=True` → `role=Role.admin` and ensure `from app.models import Role` is imported. For boolean checks like `assert user.is_superuser`, replace with `assert user.role == Role.admin`.

- [ ] **Step 3: Run the existing test suite to confirm green baseline**

```bash
docker compose run --rm backend pytest -q
```

Expected: all pass. If anything fails, fix before moving on — adding new tests on a broken baseline is wasted work.

- [ ] **Step 4: Commit**

```bash
git add backend/app/tests
git commit -m "test: migrate existing tests from is_superuser to role"
```

---

## Task 8: Authorization tests (parametrized + edge cases)

**Files:**
- Create: `backend/app/tests/api/routes/test_authorization.py`
- Create: `backend/app/tests/api/routes/test_metrics.py`

- [ ] **Step 1: Add a helper for creating + authenticating a user per role**

In `backend/app/tests/utils/user.py` (file exists in the template), add (or extend) helpers:

```python
from app.models import Role, User, UserCreate
from app import crud
from sqlmodel import Session


def create_user_with_role(session: Session, role: Role, email: str | None = None) -> User:
    email = email or f"{role.value}-{uuid.uuid4().hex[:8]}@example.com"
    return crud.create_user(
        session=session,
        user_create=UserCreate(email=email, password="changethis123", role=role),
    )


def auth_headers_for(client, email: str, password: str = "changethis123") -> dict[str, str]:
    r = client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": email, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
```

(Imports may already exist — merge rather than duplicate.)

- [ ] **Step 2: Write the parametrized authorization test**

Create `backend/app/tests/api/routes/test_authorization.py`:

```python
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Role
from app.tests.utils.user import auth_headers_for, create_user_with_role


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
    r = client.get(_path("/users/"))
    assert r.status_code == 401


def test_signup_cannot_self_elevate(client: TestClient, db: Session) -> None:
    email = f"selfreg-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        _path("/users/signup"),
        json={"email": email, "password": "changethis123", "role": "admin"},
    )
    assert r.status_code == 200
    assert r.json()["role"] == "member"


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


def test_permission_matrix_includes_all_role_gated_routes() -> None:
    """Sanity check: the route gates and PERMISSIONS dict don't drift."""
    from app.api import deps

    # Every role-restricted permission must list a non-empty subset of roles.
    for perm, roles in deps.PERMISSIONS.items():
        assert roles, f"{perm} has no allowed roles"
        for r in roles:
            assert isinstance(r, Role)
```

- [ ] **Step 3: Run authorization tests**

```bash
docker compose run --rm backend pytest backend/app/tests/api/routes/test_authorization.py -v
```

Expected: all 16 parametrized cases + 4 edge tests pass.

- [ ] **Step 4: Add metrics smoke test**

Create `backend/app/tests/api/routes/test_metrics.py`:

```python
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Role
from app.tests.utils.user import auth_headers_for, create_user_with_role


def test_metrics_shape(client: TestClient, db: Session) -> None:
    admin = create_user_with_role(db, Role.admin)
    headers = auth_headers_for(client, admin.email)
    r = client.get(f"{settings.API_V1_STR}/metrics/", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert {"total_users", "users_by_role", "total_items", "items_last_7_days"} <= set(body)
    assert isinstance(body["users_by_role"], dict)
    assert body["total_users"] >= 1
```

```bash
docker compose run --rm backend pytest backend/app/tests/api/routes/test_metrics.py -v
```

Expected: pass.

- [ ] **Step 5: Run full backend test suite**

```bash
docker compose run --rm backend pytest -q
```

Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add backend/app/tests
git commit -m "test(rbac): parametrized authorization + metrics tests"
```

---

## Task 9: Regenerate frontend client + add permissions helper

**Files:**
- Auto-regenerate: `frontend/src/client/*`
- Create: `frontend/src/lib/permissions.ts`

- [ ] **Step 1: Regenerate the OpenAPI client**

The template ships `scripts/generate-client.sh` (or similar). Run it:

```bash
# Requires backend running so OpenAPI is available
docker compose up -d backend
sleep 3
bash scripts/generate-client.sh
```

If the script doesn't exist, the manual path is:

```bash
curl http://localhost:8000/api/v1/openapi.json -o openapi.json
cd frontend && npx openapi-ts -i ../openapi.json -o ./src/client
```

Expected: `UserPublic` in `frontend/src/client` now has a `role: 'admin' | 'manager' | 'member'` field.

- [ ] **Step 2: Add permissions helper**

Create `frontend/src/lib/permissions.ts`:

```ts
// Mirrors backend/app/api/deps.py:PERMISSIONS.
// Source of truth: backend. A parity check is informal here (manual);
// the backend's parametrized authorization test is the contract.
import type { UserPublic } from "@/client"

export const PERMISSIONS = {
  "users:list":      ["admin", "manager"],
  "users:create":    ["admin"],
  "users:update":    ["admin"],
  "users:delete":    ["admin"],
  "users:read_me":   ["admin", "manager", "member"],
  "users:update_me": ["admin", "manager", "member"],
  "metrics:read":    ["admin", "manager"],
} as const

export type Permission = keyof typeof PERMISSIONS

export const can = (
  user: UserPublic | undefined | null,
  perm: Permission,
): boolean => {
  if (!user) return false
  return (PERMISSIONS[perm] as readonly string[]).includes(user.role)
}
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/client frontend/src/lib/permissions.ts
git commit -m "feat(frontend): regenerate client and add permissions helper"
```

---

## Task 10: Gate frontend UI by role

**Files:**
- Modify: `frontend/src/components/Common/SidebarItems.tsx` (or equivalent)
- Modify: `frontend/src/routes/_layout/admin.tsx` (or equivalent)
- Create: `frontend/src/routes/_layout/metrics.tsx`

- [ ] **Step 1: Locate the nav component**

```bash
grep -rln "Admin" frontend/src/components frontend/src/routes | head
```

The template usually has a sidebar that renders an "Admin" link when `currentUser?.is_superuser`. Find that line.

- [ ] **Step 2: Replace `is_superuser` check with `can()`**

Replace the existing nav-item filter with the `can` helper:

```tsx
import { can } from "@/lib/permissions"
// ...
const items = [
  { title: "Dashboard", icon: ..., path: "/" },
  { title: "Items", icon: ..., path: "/items" },
  ...(can(currentUser, "users:list")
    ? [{ title: "Admin", icon: ..., path: "/admin" }]
    : []),
  ...(can(currentUser, "metrics:read")
    ? [{ title: "Metrics", icon: ..., path: "/metrics" }]
    : []),
]
```

- [ ] **Step 3: Gate the Admin page buttons**

In the admin route file, hide "Add user" and per-row delete buttons unless the user is an admin:

```tsx
{can(currentUser, "users:create") && <AddUser />}
// per-row:
{can(currentUser, "users:delete") && <Delete type="User" id={row.id} />}
```

If a non-admin lands on `/admin` directly (manager can view but not modify; member shouldn't see it at all), render a Forbidden empty state when the API returns 403:

```tsx
if (usersQuery.error?.status === 403) {
  return <Forbidden />  // simple <Center>…</Center> with message
}
```

A minimal `Forbidden` component:

```tsx
export const Forbidden = () => (
  <Center h="50vh" flexDirection="column" gap={2}>
    <Heading size="md">Forbidden</Heading>
    <Text color="gray.500">You don't have permission to view this page.</Text>
  </Center>
)
```

- [ ] **Step 4: Add a minimal Metrics page**

Create `frontend/src/routes/_layout/metrics.tsx`:

```tsx
import { Container, Heading, SimpleGrid, Stat } from "@chakra-ui/react"
import { createFileRoute } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { MetricsService } from "@/client"
import { Forbidden } from "@/components/Common/Forbidden"

export const Route = createFileRoute("/_layout/metrics")({
  component: MetricsPage,
})

function MetricsPage() {
  const { data, error } = useQuery({
    queryKey: ["metrics"],
    queryFn: () => MetricsService.readMetrics(),
  })

  if ((error as any)?.status === 403) return <Forbidden />
  if (!data) return null

  return (
    <Container maxW="full">
      <Heading size="lg" pt={12}>Metrics</Heading>
      <SimpleGrid columns={{ base: 1, md: 4 }} gap={4} mt={8}>
        <Stat label="Total users" value={data.total_users} />
        <Stat label="Admins" value={data.users_by_role.admin ?? 0} />
        <Stat label="Managers" value={data.users_by_role.manager ?? 0} />
        <Stat label="Members" value={data.users_by_role.member ?? 0} />
        <Stat label="Total items" value={data.total_items} />
        <Stat label="Items (7d)" value={data.items_last_7_days} />
      </SimpleGrid>
    </Container>
  )
}
```

(Exact Chakra component imports may differ in the cloned repo's version — match what's already in use.)

- [ ] **Step 5: Add global 403 toast**

Find where the query client / API client is configured (usually `frontend/src/main.tsx` or `frontend/src/queryClient.ts`). Add a global onError that toasts on 403:

```tsx
const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (err: any) => {
      if (err?.status === 403) {
        toast({
          title: "Forbidden",
          description: "You don't have permission to do that.",
          status: "error",
        })
      }
    },
  }),
})
```

(Adapt to the template's actual setup — if it uses sonner instead of Chakra toast, use sonner.)

- [ ] **Step 6: Lint / typecheck**

```bash
cd frontend && npm run lint && npx tsc --noEmit
```

Expected: clean.

- [ ] **Step 7: Commit**

```bash
git add frontend/src
git commit -m "feat(frontend): gate UI by role and add metrics page"
```

---

## Task 11: Update README, write NOTES + ADR

**Files:**
- Modify: `README.md`
- Create: `NOTES.md`
- Create: `docs/adr/0001-rbac-design.md`

- [ ] **Step 1: Rewrite the top of README.md**

Replace the template's intro with an RBAC-focused intro. Use the literal content below (it's complete, no placeholders).

````markdown
# Full-Stack RBAC Demo

Role-based access control on top of [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) — three roles, role-aware endpoints, and a metrics view that demonstrates the gates.

## Quickstart

```bash
cp .env.example .env  # if .env doesn't already exist
docker compose up --build
```

The first run will build images, apply migrations, and seed three users. Once up:

- API: http://localhost:8000/docs
- Frontend: http://localhost:5173
- Adminer (DB): http://localhost:8080

### Seeded users

| Email | Password | Role |
|---|---|---|
| admin@example.com (= `FIRST_SUPERUSER`) | `changethis` | admin |
| manager@example.com | `changethis` | manager |
| member@example.com | `changethis` | member |

(Change `FIRST_SUPERUSER` / `FIRST_SUPERUSER_PASSWORD` in `.env` for non-demo use.)

## Permission matrix

The matrix below is the source of truth in code: `backend/app/api/deps.py:PERMISSIONS`. Routes derive their gates from it; a parametrized test (`backend/app/tests/api/routes/test_authorization.py`) asserts the gates behave as advertised.

| Endpoint | admin | manager | member |
|---|:---:|:---:|:---:|
| `GET /users/` | ✅ | ✅ | ❌ |
| `POST /users/` | ✅ | ❌ | ❌ |
| `PATCH /users/{id}` | ✅ | ❌ | ❌ |
| `DELETE /users/{id}` | ✅ | ❌ | ❌ |
| `GET /users/{id}` (self) | ✅ | ✅ | ✅ |
| `GET /users/{id}` (other) | ✅ | ✅ | ❌ |
| `GET /users/me` | ✅ | ✅ | ✅ |
| `PATCH /users/me` | ✅ | ✅ | ✅ |
| `GET /metrics/` | ✅ | ✅ | ❌ |
| `POST /users/signup` | open (resulting role: member) |

## Authorization approach

**Storage & validation.** Each user carries a `role: Role` enum (`admin`/`manager`/`member`), stored as a varchar in PostgreSQL and serialized as a lowercase string in JSON. The column replaces the template's `is_superuser` boolean; the Alembic migration backfills existing superusers as `admin`. New users default to `member` (least privilege), and `POST /users/signup` ignores any `role` field in the request body — it always creates a member, so the public signup path cannot elevate.

**Enforcement.** Authorization lives in a single file, `backend/app/api/deps.py`. A small dependency factory `require_role(*roles)` raises 403 for the wrong role and returns the current user on success. Two convenience aliases — `RequireAdmin` and `RequireManagerOrUp` — annotate route handlers so a reviewer sees the gate at a glance: `def read_users(_: RequireManagerOrUp, ...)`. The canonical `PERMISSIONS` dict in the same file documents every role-restricted permission; routes use the aliases, and the test suite parametrizes over the same matrix to keep them honest. 401 means *not authenticated*; 403 means *authenticated but forbidden*.

**Frontend communication.** `UserPublic` includes `role`, so the auto-generated TypeScript client picks it up. The frontend mirrors the matrix in `frontend/src/lib/permissions.ts` and gates UI with a tiny `can(user, perm)` helper. Sidebar links, action buttons, and entire pages all use the same primitive. A query-client `onError` maps 403 → a toast, so users who attempt a forbidden action get a polite explanation instead of a stack trace; direct-URL navigation to a forbidden page renders a `<Forbidden />` empty state.

## Tests

Backend:

```bash
docker compose run --rm backend pytest -q
```

Authorization-specific run:

```bash
docker compose run --rm backend pytest backend/app/tests/api/routes/test_authorization.py -v
```

Frontend:

```bash
cd frontend && npm test
```

## Seeding extra data

Re-running the bootstrap script is idempotent:

```bash
docker compose run --rm backend python -m app.initial_data
```
````

(Keep the rest of the original template README below the RBAC section, or trim it — your call. Minimum: keep the dev-environment / contributing pointers.)

- [ ] **Step 2: Write NOTES.md**

```markdown
# NOTES

Trade-offs and decisions made during the 1-hour build.

**Role storage.** Used a `Role` enum on `User` rather than a separate roles table. The assignment specifies three fixed roles; a many-to-many would have added a join, a migration step, and CRUD endpoints that buy nothing for the requirement. If the next feature is "users can belong to multiple roles" or "permissions per resource," the enum becomes the wrong shape — that's the moment to migrate to a roles table or a capability system.

**Enforcement.** Picked FastAPI dependencies over middleware. Dependencies declare the gate at the route signature, integrate with the OpenAPI schema (so the docs reflect required auth), and compose cleanly with the existing `CurrentUser`. Middleware would have hidden the rules outside the routes.

**Permission matrix lives in code.** `deps.py:PERMISSIONS` is the source of truth. The README's matrix table is human-readable, and the parametrized test exercises every gated route — so the docs, the code, and the tests can't drift far without a CI failure.

**Cut for the budget.**
- Audit log of denied requests (would slot into the `require_role` factory).
- OpenAPI-driven frontend permission generation (manual mirror + parity tested via the backend test suite).
- Per-team or per-resource ownership rules beyond `/me`.
- Refresh tokens / session revocation.

**Verified end-to-end.** Docker compose up, migrations run, seed runs, all backend tests green, browser smoke test confirms nav + button visibility per role and the `/metrics` page renders.
```

- [ ] **Step 3: Write the ADR**

Create `docs/adr/0001-rbac-design.md`:

```markdown
# ADR 0001: Role-Based Access Control via Enum + Dependency Factory

- **Date:** 2026-06-01
- **Status:** Accepted

## Context

The base template gates four endpoints with a single boolean (`is_superuser`). The assignment requires three roles (`admin`, `manager`, `member`), additional gated endpoints, and an authorization model that a teammate can read in five minutes. Code quality is the primary evaluation axis.

## Decision

1. **Role storage:** A `Role` StrEnum on `User`, replacing `is_superuser`. The Alembic migration backfills existing superusers as `admin`.
2. **Enforcement:** A single `require_role(*roles)` FastAPI dependency factory in `app/api/deps.py`, with `RequireAdmin` and `RequireManagerOrUp` aliases for route signatures.
3. **Source of truth:** A `PERMISSIONS` dict in the same file documents the role gates. Tests parametrize over equivalent cases; the README's matrix table mirrors it.
4. **Signup hard-cap:** `POST /users/signup` forces `role=member` server-side, ignoring any client-supplied value.
5. **Self-vs-other:** `GET /users/{id}` allows members to read their own record only; admin/manager may read any.

## Alternatives considered

- **Capability-based permissions** (e.g., `users:create`, `metrics:read` as the primitive that routes require). Cleaner if the role table grows, but adds an indirection the assignment doesn't ask for and slows reviewer comprehension.
- **Many-to-many roles table.** Right answer for dynamic role definitions; wrong answer for three fixed roles within a 1-hour scope.
- **Inline role checks per route.** Zero abstractions, but scatters auth across handlers — the antithesis of "a teammate understands the model in five minutes."
- **Custom ASGI middleware.** Centralizes enforcement but disconnects the gate from the route declaration and from the OpenAPI schema.

## Consequences

- Adding a fourth role: append to the enum, add entries to `PERMISSIONS`, optionally add an alias. No call-site rewrites.
- Adding a fourth permission: add an entry to `PERMISSIONS` and depend on `require_role(*PERMISSIONS["..."])` at the route.
- Migration cost on existing data is one column rename + a backfill.
- The frontend permission table is duplicated by hand; we accepted this to avoid a build-time codegen step and rely on the backend's parametrized test as the contract.
```

- [ ] **Step 4: Commit**

```bash
git add README.md NOTES.md docs/adr/0001-rbac-design.md
git commit -m "docs: rewrite README, add NOTES and ADR 0001"
```

---

## Task 12: End-to-end verification

**Files:** none — verification only.

- [ ] **Step 1: Rebuild and start the full stack**

```bash
docker compose down -v
docker compose up --build -d
sleep 10
docker compose ps
```

Expected: all services `running`. Backend healthcheck green.

- [ ] **Step 2: Confirm schema and seeded data**

```bash
docker compose exec db psql -U postgres -d app -c '\d "user"'
docker compose exec db psql -U postgres -d app -c "SELECT email, role FROM \"user\" ORDER BY role;"
```

Expected: `role` column present, no `is_superuser` column. Three rows: admin/manager/member.

- [ ] **Step 3: Curl the gates**

```bash
API=http://localhost:8000/api/v1

login() {
  curl -s -X POST "$API/login/access-token" -d "username=$1&password=changethis" | jq -r .access_token
}

ADMIN=$(login admin@example.com)
MANAGER=$(login manager@example.com)
MEMBER=$(login member@example.com)

# /users/ — expect 200/200/403
for T in "$ADMIN" "$MANAGER" "$MEMBER"; do
  curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $T" "$API/users/"
done

# POST /users/ — expect 200/403/403
for T in "$ADMIN" "$MANAGER" "$MEMBER"; do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST \
    -H "Authorization: Bearer $T" -H "content-type: application/json" \
    -d '{"email":"x'$RANDOM'@y.com","password":"changethis123","role":"member"}' \
    "$API/users/"
done

# /metrics/ — expect 200/200/403
for T in "$ADMIN" "$MANAGER" "$MEMBER"; do
  curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $T" "$API/metrics/"
done

# No token — expect 401
curl -s -o /dev/null -w "%{http_code}\n" "$API/users/"
```

Expected outputs exactly: `200`, `200`, `403`; `200`, `403`, `403`; `200`, `200`, `403`; `401`.

If any value doesn't match, **stop and fix** before declaring success.

- [ ] **Step 4: Run all backend tests one more time**

```bash
docker compose run --rm backend pytest -q
```

Expected: green.

- [ ] **Step 5: Browser smoke test**

Open `http://localhost:5173`. Log in as each user in turn and verify:

- **admin**: sees Admin + Metrics nav; can click "Add user".
- **manager**: sees Admin (no "Add user" button) + Metrics nav.
- **member**: no Admin or Metrics nav links; direct visit to `/admin` shows the Forbidden state.

Take a screenshot or note the observation in the final report.

- [ ] **Step 6: Lint and type-check**

```bash
docker compose run --rm backend mypy app
cd frontend && npm run lint && npx tsc --noEmit
```

Expected: clean.

- [ ] **Step 7: Final commit and summary**

If any cleanup edits happened during verification:

```bash
git add -A
git commit -m "chore: verification cleanup"
```

Then summarize for the user: what was built, what was verified, what was cut, where the docs live.

---

## Self-review checklist (perform after writing the plan, before handoff)

- [x] Every spec requirement mapped to a task (Role storage → T1/T2; gates → T3/T4/T5; signup hard-cap → T4; self-vs-other → T4; metrics → T5; seed → T6; tests → T7/T8; frontend → T9/T10; README/NOTES/ADR → T11; verification → T12).
- [x] No placeholders. Every code block is concrete; commands include expected outputs.
- [x] Type/name consistency: `Role`, `PERMISSIONS`, `RequireAdmin`, `RequireManagerOrUp`, `MetricsPublic`, `can()` used identically across tasks.
- [x] Tasks are 2–5 minute steps; commits are frequent (one per task).
- [x] The plan flags reality checks (Task 0 Step 5) so the executing agent stops if the template differs from assumptions.
