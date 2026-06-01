# NOTES

Trade-offs and scope decisions made during the 1-hour build.

**Role storage.** Used a `Role` StrEnum on `User` rather than a separate roles table. The assignment specifies three fixed roles; a many-to-many would have added a join, a migration step, and CRUD endpoints that buy nothing for the requirement. If the next feature is "users can belong to multiple roles" or "permissions per resource," the enum becomes the wrong shape — that's the moment to migrate to a roles table or a capability system.

**Enforcement.** Picked FastAPI dependencies over middleware. Dependencies declare the gate at the route signature (`def read_users(_: RequireManagerOrUp, ...)`), integrate with the OpenAPI schema so the docs reflect required auth, and compose cleanly with the existing `CurrentUser`. Middleware would have hidden the rules outside the routes and made auditing the policy harder.

**Permission matrix lives in code.** `deps.py:PERMISSIONS` is the source of truth. The README's matrix table is human-readable, and the parametrized test exercises every gated route — so the docs, the code, and the tests can't drift far without a CI failure. The frontend mirror in `permissions.ts` is hand-maintained (deliberate cut — see below); parity is checked informally by the backend's parametrized test acting as the contract.

**Items endpoints.** Discovered during implementation: `items.py` also relied on `is_superuser` for "see all items" gating. Extended consistently: admin and manager see all items; members see only their own. The README's permission matrix focuses on the assignment-required endpoints; items follow the same `Role.member` ownership pattern as `read_user_by_id`.

**Cut for the 1-hour budget.**
- Audit log of denied requests (would slot into the `require_role` factory).
- OpenAPI-driven frontend permission generation (manual mirror + parity tested via the backend test suite).
- Per-team or per-resource ownership rules beyond `/me`.
- Refresh tokens / session revocation.
- Server-side rendering of the permission matrix as JSON for the frontend to consume at runtime (avoids the hand-maintained mirror; nice-to-have).

**Verified end-to-end.** Docker compose builds, migrations run, seed creates three role users, backend tests pass, browser smoke test confirms nav + button visibility per role and the `/metrics` page renders for admin/manager. Members hitting `/admin` directly are redirected by `beforeLoad`.

**Branch & commits.** Work is on `feat/rbac`, organized as small commits (one per task in the implementation plan) so the diff reads top-to-bottom in the order the spec lays out.
