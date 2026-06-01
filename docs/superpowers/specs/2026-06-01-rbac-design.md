---
title: Role-Based Access Control (RBAC) for full-stack-fastapi-template
date: 2026-06-01
status: approved
---

# RBAC Design

## Context

The assignment ([evios/Fullstack-Dev-Test-Task](https://github.com/evios/Fullstack-Dev-Test-Task)) asks for role-based access control on top of [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template). The template currently has only an `is_superuser: bool` flag and four endpoints gated by `get_current_active_superuser`. We need to introduce three roles (`admin`, `manager`, `member`), gate the documented endpoints accordingly, expose a metrics endpoint, surface role in the frontend, and ship documentation that a reviewer can absorb in five minutes.

**Evaluation weights**: code quality 60%, tests + docs 30%, polish 10%. Time budget: ~1 hour.

## Goals & non-goals

**Goals**
- Three roles with clear, extensible storage and validation.
- Documented permission matrix that the code references as the source of truth (no drift).
- HTTP semantics: 401 unauthenticated, 403 forbidden, 404 missing.
- Frontend hides inaccessible features and handles 403 gracefully.
- End-to-end verification via Docker compose.

**Non-goals (cut for budget)**
- Many-to-many roles table (over-engineering for 3 fixed roles).
- Per-resource ownership rules beyond `/me` (e.g., manager-of-team scoping).
- Audit log of denied requests.
- Permission matrix pulled from OpenAPI into the frontend at build time (manual mirror with a parity test instead).

## §1 — Data model

Add a `Role` enum and a `role` column on `User`, replacing `is_superuser`.

```python
# app/models.py
from enum import StrEnum

class Role(StrEnum):
    admin = "admin"
    manager = "manager"
    member = "member"

class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    role: Role = Field(default=Role.member)   # replaces is_superuser
    full_name: str | None = Field(default=None, max_length=255)
```

- `StrEnum` → lowercase strings in JSON, varchar in PG, type-safe in Python.
- Default `member` enforces least privilege.
- `POST /users/signup` hard-codes `role=member` server-side so callers can't elevate themselves.
- Alembic migration: add `role` column with default `'member'`, backfill (`is_superuser=True → 'admin'`), drop `is_superuser`.

## §2 — Authorization layer

A single file (`app/api/deps.py`) carries the whole authorization model.

```python
# app/api/deps.py — additions
from app.models import Role

def require_role(*allowed: Role) -> Callable[[CurrentUser], User]:
    """Dependency factory: only users whose role is in `allowed` may proceed."""
    def _check(current_user: CurrentUser) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The user doesn't have enough privileges",
            )
        return current_user
    return _check

# Canonical permission matrix — source of truth.
PERMISSIONS: dict[str, tuple[Role, ...]] = {
    "users:list":      (Role.admin, Role.manager),
    "users:create":    (Role.admin,),
    "users:update":    (Role.admin,),
    "users:delete":    (Role.admin,),
    "users:read_me":   (Role.admin, Role.manager, Role.member),
    "users:update_me": (Role.admin, Role.manager, Role.member),
    "metrics:read":    (Role.admin, Role.manager),
}

RequireAdmin       = Annotated[User, Depends(require_role(Role.admin))]
RequireManagerOrUp = Annotated[User, Depends(require_role(Role.admin, Role.manager))]
```

`get_current_active_superuser` is removed; callers migrate to `RequireAdmin` or `RequireManagerOrUp`.

- **401** = no/invalid token (already handled by `get_current_user`).
- **403** = authenticated but forbidden role (`require_role`).
- **404** = genuinely missing resource (unchanged).

## §3 — Backend endpoints

```python
# app/api/routes/users.py
@router.get("/", response_model=UsersPublic)
def read_users(_: RequireManagerOrUp, session: SessionDep, ...): ...

@router.post("/", response_model=UserPublic)
def create_user(_: RequireAdmin, session: SessionDep, ...): ...

@router.patch("/{user_id}")
def update_user(_: RequireAdmin, ...): ...

@router.delete("/{user_id}")
def delete_user(_: RequireAdmin, ...): ...

# /me endpoints unchanged — any authenticated user
@router.get("/me")
def read_user_me(current_user: CurrentUser): ...

# Members can view their own record; admin/manager can view any
@router.get("/{user_id}")
def read_user_by_id(user_id, session, current_user: CurrentUser):
    if current_user.role == Role.member and current_user.id != user_id:
        raise HTTPException(403, "Insufficient permissions")
    ...
```

```python
# app/api/routes/metrics.py — new
router = APIRouter(prefix="/metrics", tags=["metrics"])

class MetricsPublic(SQLModel):
    total_users: int
    users_by_role: dict[Role, int]
    total_items: int
    items_last_7_days: int

@router.get("/", response_model=MetricsPublic)
def read_metrics(_: RequireManagerOrUp, session: SessionDep) -> MetricsPublic:
    # SELECT count(User), group_by role; count(Item); count(Item where created_at >= now()-7d)
    ...
```

Wired into `app/api/main.py`. `UserPublic` exposes `role`. After backend changes, run the template's `scripts/generate-client.sh` to regenerate the TypeScript client so the frontend sees `role` on `UserPublic`.

**Note on the PERMISSIONS matrix scope**: it documents role-only gates. The `read_user_by_id` self-vs-other rule is a nuance that lives inline in the handler (the matrix can't express "self only" cleanly without growing into a capability system). The parity test in §5 only checks role-gated routes against the matrix.

## §4 — Frontend

```ts
// src/lib/permissions.ts — mirrors backend deps.py:PERMISSIONS
// Source of truth: backend/app/api/deps.py. A parity test asserts they match.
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

export const can = (user: UserPublic | undefined, perm: Permission): boolean =>
  !!user && (PERMISSIONS[perm] as readonly string[]).includes(user.role)
```

UI gating:
- Sidebar/nav: Admin link rendered when `can(user, "users:list")`. Metrics link when `can(user, "metrics:read")`.
- Admin page: "Add user" button hidden unless `can(user, "users:create")`. Row-level edit/delete hidden for non-admins.
- Role rendered as a badge on the top bar and in the user table.

Error handling:
- 401 → existing redirect to login (unchanged).
- 403 → toast "You don't have permission to do that." Direct-URL access to a forbidden page renders a "Forbidden" empty state, not a crash.

## §5 — Tests

Focus: authorization paths, not the template's existing happy-paths.

```python
# backend/app/tests/api/routes/test_authorization.py
CASES = [
    # (method, path, role, expected_status)
    ("GET",    "/api/v1/users/",   Role.admin,   200),
    ("GET",    "/api/v1/users/",   Role.manager, 200),
    ("GET",    "/api/v1/users/",   Role.member,  403),
    ("POST",   "/api/v1/users/",   Role.admin,   200),
    ("POST",   "/api/v1/users/",   Role.manager, 403),
    ("POST",   "/api/v1/users/",   Role.member,  403),
    ("GET",    "/api/v1/metrics/", Role.admin,   200),
    ("GET",    "/api/v1/metrics/", Role.manager, 200),
    ("GET",    "/api/v1/metrics/", Role.member,  403),
    ("GET",    "/api/v1/users/me", Role.admin,   200),
    ("GET",    "/api/v1/users/me", Role.manager, 200),
    ("GET",    "/api/v1/users/me", Role.member,  200),
]
```

Plus:
- `test_unauthenticated_returns_401` — no token → 401, not 403.
- `test_signup_cannot_self_elevate` — body with `role=admin` still creates a `member`.
- `test_member_can_read_self_but_not_others` — `GET /users/{id}` as member → self 200, other 403.
- `test_permission_matrix_matches_routes` — sanity test that `PERMISSIONS` and route dependencies don't drift.
- Existing tests that assumed `is_superuser` are migrated to `role=admin`.

## §6 — Documentation deliverables

**`README.md`** updated with:
- Quickstart: `docker compose up --build`, migrations + seed run automatically, app at `http://localhost:5173`.
- Permission matrix table (cross-referenced with `deps.py:PERMISSIONS`).
- 3-paragraph "Authorization approach" section covering storage & validation, enforcement, and frontend communication.
- Seeded test users: `admin@example.com` / `manager@example.com` / `member@example.com`, all password `changethis`.
- Test commands: `docker compose run backend pytest`, `cd frontend && npm test`.

**`NOTES.md`** (~150 words) — scope and trade-offs: why role enum vs. roles table, why FastAPI dependencies vs. custom middleware, what was cut, what's next.

**`docs/adr/0001-rbac-design.md`** (~300 words) — formal record of the role-enum + dependency-factory + central matrix decision, alternatives considered (permission-based capabilities; inline checks), why rejected.

## §7 — Verification (Docker end-to-end)

1. `docker compose up --build -d` → all services healthy.
2. Migrations run on backend startup; verify `user.role` exists, `is_superuser` is gone.
3. Seed creates the three role users; verify with `SELECT email, role FROM "user";`.
4. `docker compose exec backend pytest -q` — all green.
5. Smoke test gates via curl: per-role token → matrix of expected 200/403; no token → 401.
6. Browser test: log in as each role, confirm nav + button visibility and Forbidden state.
7. `mypy app` and `npm run lint` clean.

Stop and report at the first failure rather than press on.

## Out of scope (explicit)

- Many-to-many roles, custom permissions per user, role inheritance.
- Audit logging.
- OpenAPI → frontend permission generation (manual mirror + parity test).
- Per-team / per-resource ownership beyond `/me`.
