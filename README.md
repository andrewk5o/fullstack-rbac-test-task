# Full-Stack RBAC Demo

Role-based access control on top of [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) — three roles, role-aware endpoints, and a metrics view that demonstrates the gates.

## Quickstart

Requires Docker Desktop (or compatible Docker + Compose v2). The repo ships a working `.env` with the demo defaults — no setup needed for first run.

```bash
docker compose up --build
```

The first run builds images, applies migrations, and seeds three users (~2–3 minutes; subsequent runs are seconds). Once everything reports healthy:

- Frontend (log in here): <http://localhost:5173>
- API docs (interactive): <http://localhost:8000/docs>
- Adminer (DB browser): <http://localhost:8080> — system `PostgreSQL`, server `db`, user `postgres`, password `changethis`, database `app`

To stop: `docker compose down`. To stop **and wipe the database**: `docker compose down -v`.

### Seeded users

| Email | Password | Role |
|---|---|---|
| `admin@example.com` (= `FIRST_SUPERUSER`) | `changethis` | admin |
| `manager@example.com` | `changethis` | manager |
| `member@example.com` | `changethis` | member |

Change `FIRST_SUPERUSER` / `FIRST_SUPERUSER_PASSWORD` in `.env` for non-demo use.

## Permission matrix

The matrix below mirrors [`backend/app/api/deps.py:PERMISSIONS`](backend/app/api/deps.py). Routes use the `RequireAdmin` / `RequireManagerOrUp` aliases declared next to it for enforcement, and a parametrized test (`backend/tests/api/routes/test_authorization.py`) asserts every gated route behaves as advertised. The `PERMISSIONS` dict + the matrix + the test stay in sync the way docs, types, and tests usually do: by intention and review, with the test as the runtime contract.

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
| `DELETE /users/me` | ❌¹ | ✅ | ✅ |
| `GET /metrics/` | ✅ | ✅ | ❌ |
| `POST /users/signup` | open — resulting role is always `member` |

¹ Admins cannot delete themselves via `/me` (prevents lockout).

## Authorization approach

**Storage & validation.** Each user carries a `role: Role` enum (`admin`/`manager`/`member`), stored as a varchar in PostgreSQL and serialized as a lowercase string in JSON. The column replaces the template's `is_superuser` boolean; the Alembic migration backfills existing superusers as `admin`. New users default to `member` (least privilege), and `POST /users/signup` overwrites any `role` field in the request body — the public signup path cannot elevate.

**Enforcement.** Authorization lives in a single file, `backend/app/api/deps.py`. A small dependency factory `require_role(*roles)` raises 403 for the wrong role and returns the current user on success. Two convenience aliases — `RequireAdmin` and `RequireManagerOrUp` — annotate route handlers so a reviewer sees the gate at a glance: `def read_users(_: RequireManagerOrUp, ...)`. The canonical `PERMISSIONS` dict in the same file documents every role-restricted permission; the test suite parametrizes over the same matrix to keep code and docs honest. HTTP semantics: **401** for unauthenticated, **403** for authenticated-but-forbidden, **404** for missing resources.

**Frontend communication.** `UserPublic` includes `role`, so the auto-generated TypeScript client picks it up. The frontend mirrors the matrix in [`frontend/src/lib/permissions.ts`](frontend/src/lib/permissions.ts) and gates UI with a tiny `can(user, perm)` helper. Sidebar links, action buttons, and entire pages all use the same primitive. A query-client `onError` hook maps 401 → redirect to login and 403 → a toast ("You don't have permission to do that."), so users who attempt a forbidden action get a polite explanation instead of a stack trace. Direct-URL navigation to a forbidden page is intercepted by the route's `beforeLoad` and redirected.

## Tests

Backend (all):

```bash
docker compose exec backend pytest -q
```

Authorization-specific:

```bash
docker compose exec backend pytest app/tests/api/routes/test_authorization.py -v
# or, if you prefer running from outside the container with uv:
cd backend && uv run pytest tests/api/routes/test_authorization.py -v
```

Frontend (Playwright E2E):

```bash
cd frontend && bun run test
```

## Seeding extra data

Re-running the bootstrap script is idempotent:

```bash
docker compose exec backend python -m app.initial_data
```

## Documentation pointers

- **Design spec**: [`docs/superpowers/specs/2026-06-01-rbac-design.md`](docs/superpowers/specs/2026-06-01-rbac-design.md)
- **Implementation plan**: [`docs/superpowers/plans/2026-06-01-rbac-implementation.md`](docs/superpowers/plans/2026-06-01-rbac-implementation.md)
- **ADR 0001**: [`docs/adr/0001-rbac-design.md`](docs/adr/0001-rbac-design.md)
- **Trade-offs & scope notes**: [`NOTES.md`](NOTES.md)

---

# Upstream: Full Stack FastAPI Template

Original template README follows. RBAC additions documented above.

<a href="https://github.com/fastapi/full-stack-fastapi-template/actions?query=workflow%3A%22Test+Docker+Compose%22" target="_blank"><img src="https://github.com/fastapi/full-stack-fastapi-template/workflows/Test%20Docker%20Compose/badge.svg" alt="Test Docker Compose"></a>
<a href="https://github.com/fastapi/full-stack-fastapi-template/actions?query=workflow%3A%22Test+Backend%22" target="_blank"><img src="https://github.com/fastapi/full-stack-fastapi-template/workflows/Test%20Backend/badge.svg" alt="Test Backend"></a>
<a href="https://coverage-badge.samuelcolvin.workers.dev/redirect/fastapi/full-stack-fastapi-template" target="_blank"><img src="https://coverage-badge.samuelcolvin.workers.dev/fastapi/full-stack-fastapi-template.svg" alt="Coverage"></a>

## Technology Stack and Features

- ⚡ [**FastAPI**](https://fastapi.tiangolo.com) for the Python backend API.
  - 🧰 [SQLModel](https://sqlmodel.tiangolo.com) for the Python SQL database interactions (ORM).
  - 🔍 [Pydantic](https://docs.pydantic.dev), used by FastAPI, for the data validation and settings management.
  - 💾 [PostgreSQL](https://www.postgresql.org) as the SQL database.
- 🚀 [React](https://react.dev) for the frontend.
  - 💃 Using TypeScript, hooks, [Vite](https://vitejs.dev), and other parts of a modern frontend stack.
  - 🎨 [Tailwind CSS](https://tailwindcss.com) and [shadcn/ui](https://ui.shadcn.com) for the frontend components.
  - 🤖 An automatically generated frontend client.
  - 🧪 [Playwright](https://playwright.dev) for End-to-End testing.
  - 🦇 Dark mode support.
- 🐋 [Docker Compose](https://www.docker.com) for development and production.
- 🔒 Secure password hashing by default.
- 🔑 JWT (JSON Web Token) authentication.
- 📫 Email based password recovery.
- 📬 [Mailcatcher](https://mailcatcher.me) for local email testing during development.
- ✅ Tests with [Pytest](https://pytest.org).
- 📞 [Traefik](https://traefik.io) as a reverse proxy / load balancer.
- 🚢 Deployment instructions using Docker Compose, including how to set up a frontend Traefik proxy to handle automatic HTTPS certificates.
- 🏭 CI (continuous integration) and CD (continuous deployment) based on GitHub Actions.

### Dashboard Login

[![API docs](img/login.png)](https://github.com/fastapi/full-stack-fastapi-template)

### Dashboard - Admin

[![API docs](img/dashboard.png)](https://github.com/fastapi/full-stack-fastapi-template)

### Dashboard - Items

[![API docs](img/dashboard-items.png)](https://github.com/fastapi/full-stack-fastapi-template)

### Dashboard - Dark Mode

[![API docs](img/dashboard-dark.png)](https://github.com/fastapi/full-stack-fastapi-template)

### Interactive API Documentation

[![API docs](img/docs.png)](https://github.com/fastapi/full-stack-fastapi-template)

## How To Use It

You can **just fork or clone** this repository and use it as is.

✨ It just works. ✨

### How to Use a Private Repository

If you want to have a private repository, GitHub won't allow you to simply fork it as it doesn't allow changing the visibility of forks.

But you can do the following:

- Create a new GitHub repo, for example `my-full-stack`.
- Clone this repository manually, set the name with the name of the project you want to use, for example `my-full-stack`:

```bash
git clone git@github.com:fastapi/full-stack-fastapi-template.git my-full-stack
```

- Enter into the new directory:

```bash
cd my-full-stack
```

- Set the new origin to your new repository, copy it from the GitHub interface, for example:

```bash
git remote set-url origin git@github.com:octocat/my-full-stack.git
```

- Add this repo as another "remote" to allow you to get updates later:

```bash
git remote add upstream git@github.com:fastapi/full-stack-fastapi-template.git
```

- Push the code to your new repository:

```bash
git push -u origin master
```

### Update From the Original Template

After cloning the repository, and after doing changes, you might want to get the latest changes from this original template.

- Make sure you added the original repository as a remote, you can check it with:

```bash
git remote -v

origin    git@github.com:octocat/my-full-stack.git (fetch)
origin    git@github.com:octocat/my-full-stack.git (push)
upstream    git@github.com:fastapi/full-stack-fastapi-template.git (fetch)
upstream    git@github.com:fastapi/full-stack-fastapi-template.git (push)
```

- Pull the latest changes without merging:

```bash
git pull --no-commit upstream master
```

This will download the latest changes from this template without committing them, that way you can check everything is right before committing.

- If there are conflicts, solve them in your editor.

- Once you are done, commit the changes:

```bash
git merge --continue
```

### Configure

You can then update configs in the `.env` files to customize your configurations.

Before deploying it, make sure you change at least the values for:

- `SECRET_KEY`
- `FIRST_SUPERUSER_PASSWORD`
- `POSTGRES_PASSWORD`

You can (and should) pass these as environment variables from secrets.

Read the [deployment.md](./deployment.md) docs for more details.

### Generate Secret Keys

Some environment variables in the `.env` file have a default value of `changethis`.

You have to change them with a secret key, to generate secret keys you can run the following command:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the content and use that as password / secret key. And run that again to generate another secure key.

## How To Use It - Alternative With Copier

This repository also supports generating a new project using [Copier](https://copier.readthedocs.io).

It will copy all the files, ask you configuration questions, and update the `.env` files with your answers.

### Install Copier

You can install Copier with:

```bash
pip install copier
```

Or better, if you have [`pipx`](https://pipx.pypa.io/), you can run it with:

```bash
pipx install copier
```

**Note**: If you have `pipx`, installing copier is optional, you could run it directly.

### Generate a Project With Copier

Decide a name for your new project's directory, you will use it below. For example, `my-awesome-project`.

Go to the directory that will be the parent of your project, and run the command with your project's name:

```bash
copier copy https://github.com/fastapi/full-stack-fastapi-template my-awesome-project --trust
```

If you have `pipx` and you didn't install `copier`, you can run it directly:

```bash
pipx run copier copy https://github.com/fastapi/full-stack-fastapi-template my-awesome-project --trust
```

**Note** the `--trust` option is necessary to be able to execute a [post-creation script](https://github.com/fastapi/full-stack-fastapi-template/blob/master/.copier/update_dotenv.py) that updates your `.env` files.

### Input Variables

Copier will ask you for some data, you might want to have at hand before generating the project.

But don't worry, you can just update any of that in the `.env` files afterwards.

The input variables, with their default values (some auto generated) are:

- `project_name`: (default: `"FastAPI Project"`) The name of the project, shown to API users (in .env).
- `stack_name`: (default: `"fastapi-project"`) The name of the stack used for Docker Compose labels and project name (no spaces, no periods) (in .env).
- `secret_key`: (default: `"changethis"`) The secret key for the project, used for security, stored in .env, you can generate one with the method above.
- `first_superuser`: (default: `"admin@example.com"`) The email of the first superuser (in .env).
- `first_superuser_password`: (default: `"changethis"`) The password of the first superuser (in .env).
- `smtp_host`: (default: "") The SMTP server host to send emails, you can set it later in .env.
- `smtp_user`: (default: "") The SMTP server user to send emails, you can set it later in .env.
- `smtp_password`: (default: "") The SMTP server password to send emails, you can set it later in .env.
- `emails_from_email`: (default: `"info@example.com"`) The email account to send emails from, you can set it later in .env.
- `postgres_password`: (default: `"changethis"`) The password for the PostgreSQL database, stored in .env, you can generate one with the method above.
- `sentry_dsn`: (default: "") The DSN for Sentry, if you are using it, you can set it later in .env.

## Backend Development

Backend docs: [backend/README.md](./backend/README.md).

## Frontend Development

Frontend docs: [frontend/README.md](./frontend/README.md).

## Deployment

Deployment docs: [deployment.md](./deployment.md).

## Development

General development docs: [development.md](./development.md).

This includes using Docker Compose, custom local domains, `.env` configurations, etc.

## Release Notes

Check the file [release-notes.md](./release-notes.md).

## License

The Full Stack FastAPI Template is licensed under the terms of the MIT license.
