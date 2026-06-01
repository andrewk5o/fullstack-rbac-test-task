# ADR 0001: Role-Based Access Control via Enum + Dependency Factory

- **Date:** 2026-06-01
- **Status:** Accepted

## Context

The base template (full-stack-fastapi-template) gates four endpoints with a single boolean (`is_superuser`). The assignment requires three roles (`admin`, `manager`, `member`), additional gated endpoints (including a new `/metrics/`), and an authorization model that a teammate can read in five minutes. Code readability and maintainability are the primary evaluation axes (60%); tests and documentation are secondary (30%); polish accounts for the remainder. Time budget is roughly one hour.

## Decision

1. **Role storage.** A `Role` `StrEnum` on `User`, replacing `is_superuser`. Stored as `varchar(16)` in PostgreSQL, serialized as a lowercase string in JSON. An Alembic migration backfills existing superusers as `admin`.
2. **Enforcement.** A single `require_role(*roles)` FastAPI dependency factory in `backend/app/api/deps.py`, with `RequireAdmin` and `RequireManagerOrUp` `Annotated` aliases for ergonomic route signatures.
3. **Source of truth.** A `PERMISSIONS` dict in the same file documents role-restricted permissions. The README's matrix mirrors it; the parametrized authorization test exercises equivalent cases over every gated route.
4. **Signup hard-cap.** `POST /users/signup` overwrites any client-supplied `role` with `Role.member`, so the public signup path cannot elevate.
5. **Self-vs-other.** `GET /users/{id}` allows members to read their own record only; admin and manager may read any. The check is inline (the matrix expresses role-only gates; "self only" is a per-resource concern that would balloon the matrix).
6. **Frontend mirror.** `frontend/src/lib/permissions.ts` exports the same shape as the backend matrix, plus a `can(user, perm)` helper. Sidebar links, buttons, and route `beforeLoad` guards all funnel through it.
7. **HTTP semantics.** 401 = unauthenticated, 403 = authenticated but forbidden role, 404 = missing resource. The frontend distinguishes 401 (redirect to login) from 403 (toast + remain on page).

## Alternatives considered

- **Capability-based permissions** — define primitives like `users:create` and have routes require capabilities rather than roles. Cleaner if the role table grows or roles become dynamic, but it adds an indirection the assignment doesn't ask for and slows reviewer comprehension of "what can a manager do?" Rejected for the current scope; the `PERMISSIONS` matrix is a lightweight stepping stone toward this if needed later.
- **Many-to-many roles table.** Right answer when roles are admin-defined or users have multiple roles. Wrong answer for three fixed roles within a one-hour budget; adds a join, schema migrations, and admin-UI surface area that the assignment doesn't require.
- **Inline role checks per handler.** Zero abstractions, but scatters authorization across handlers — the antithesis of "a teammate understands the model in five minutes." Rejected.
- **Custom ASGI middleware.** Centralizes enforcement but disconnects the gate from the route declaration and from the generated OpenAPI schema. Dependencies win on visibility.

## Consequences

- **Adding a fourth role** (e.g., `auditor`): append to the enum, add entries to `PERMISSIONS`, optionally add a new `Annotated` alias. Call sites unchanged.
- **Adding a fourth permission**: add an entry to `PERMISSIONS` and use it at the route. The parametrized test grows by one row.
- **Migration cost on existing data**: a single column add + backfill + drop. Reversible via `downgrade`.
- **Frontend mirror is hand-maintained.** Accepted to avoid a build-time codegen step inside the one-hour budget. The backend's parametrized authorization test acts as the contract; any divergence between the frontend's UI gating and the actual API response (e.g., a "show button" / "API rejects") gets caught in browser smoke-testing.
- **`items.py` benefited from the same model.** Role-aware ownership replaces `is_superuser`-based ownership cleanly without any new abstractions.
