# Phase 1: Foundation

Repo setup, Docker, authentication with role-based access, the layout shell and the design system.

## What was built

### Backend (`backend/`)

| File | What it does |
| --- | --- |
| `app/main.py` | Creates the FastAPI app: CORS, request-id middleware, error handlers, `/api/v1` routes, Mongo index creation on startup. |
| `app/core/config.py` | All settings from environment variables (`pydantic-settings`). No secret has a default. |
| `app/core/logging.py` | Structured logging with `structlog` (JSON in production, readable in dev). |
| `app/core/middleware.py` | Gives every request an id, logs method/path/status/time, returns `X-Request-ID`. |
| `app/core/errors.py` | One error format: `{"error": {"code", "message", "details", "request_id"}}` for every failure. |
| `app/core/security.py` | bcrypt hashing, JWT access/refresh tokens, reset-token hashing. |
| `app/core/database.py` | Async MongoDB client (PyMongo async API) and the index list. |
| `app/core/redis.py` | Async Redis client. |
| `app/core/rate_limit.py` | Fixed-window rate limiter on Redis (per IP and per email). |
| `app/api/deps.py` | `get_current_user`, `require_roles(...)` dependencies. |
| `app/api/v1/auth.py` | login, refresh, logout, forgot/reset password, me, change password. |
| `app/api/v1/users.py` | Admin user management: list (search, filter, sort, paginate), create, get, edit, deactivate. |
| `app/api/v1/health.py` | `/health` (liveness) and `/health/ready` (Mongo + Redis checks). |
| `app/models/` | Pydantic schemas for users, pagination and audit entries. |
| `app/services/` | Business rules for auth, users and audit logging, kept apart from HTTP code. |
| `app/scripts/seed.py` | Creates one demo user per role (idempotent). |
| `tests/` | 41 pytest tests, 96% coverage of `app/`. |

### Frontend (`frontend/`)

| Path | What it does |
| --- | --- |
| `src/index.css` | Design tokens: neutral greys, one blue accent, severity colours reserved for alerts, light + dark. |
| `src/components/ui/` | shadcn/ui components (button, input, select, dialog, dropdown, table, tooltip, toast...). |
| `src/components/layout/` | App shell: collapsible sidebar, mobile drawer, top bar with page search (`/` to focus), notifications, theme switch, profile menu. |
| `src/components/states/` | Empty state, error state with retry and request reference, loading skeleton. |
| `src/components/auth/Guards.tsx` | `RequireAuth`, `RequireRole`, `RedirectIfAuthed`. |
| `src/lib/api.ts` | Fetch wrapper: bearer token, silent refresh on 401 (one shared refresh), typed `ApiError`. |
| `src/stores/` | Zustand: auth session (memory only) and UI preferences (saved). |
| `src/config/nav.ts` | Navigation by role. Pages from later phases show as "Soon" and are not clickable. |
| `src/pages/` | Login, forgot password, reset password, dashboard, users, 403, 404. |
| `src/__tests__/` | 23 Vitest + React Testing Library tests. |

### Infrastructure

`docker-compose.yml` (mongo, redis, api, frontend), `backend/Dockerfile`, `frontend/Dockerfile` + `nginx.conf`,
`.env.example`, `.github/workflows/ci.yml` (lint, type-check, tests, coverage gate 70%, Docker build).

## Decisions and assumptions

- **PyMongo async instead of Motor.** Motor is deprecated in favour of PyMongo's native async API.
- **Refresh token rotation with reuse detection.** Each refresh consumes the old token (atomic `GETDEL`); presenting
  a used token revokes every session of that user. This is the OWASP-recommended pattern.
- **Access token in memory, not localStorage.** XSS cannot steal a long-lived credential; reloads restore the
  session through the httpOnly cookie.
- **Soft delete for users.** Keeps audit history and (later) incident links valid.
- **Audit entries from day one.** Logins, password changes and user edits are recorded now; the viewer page ships in Phase 6.
- **Password reset without email.** No SMTP yet: the reset link is printed in the API log. SMTP can be added
  later with no API change.
- **MinIO deferred to Phase 2.** It is only needed once snapshots and heatmaps exist.
- **Demo emails use `example.com`**, a domain reserved for documentation, so no real inbox is ever involved.

## How to run

See the README quick start. In short: `cp .env.example .env`, fill `JWT_SECRET` and `SEED_ADMIN_PASSWORD`,
`docker compose up --build -d`, `docker compose exec api python -m app.scripts.seed`, open http://localhost:8080.

## How to test

```bash
cd backend && pytest --cov      # needs MongoDB on localhost:27017
cd frontend && npm test
```

Manual checks:

1. `curl localhost:8080/api/v1/health/ready` returns `{"status":"ok","checks":{"mongo":"ok","redis":"ok"}}`.
2. Six wrong passwords in a minute for one email returns HTTP 429 with a `Retry-After` header.
3. Sign in, reload the page: you stay signed in (refresh cookie).
4. Sign in as the officer and open `/users`: you get the "No access" page.

## Demo script (about 3 minutes)

1. Open http://localhost:8080. You land on **Sign in** because you're not signed in.
2. Click **Sign in** with empty fields: inline errors appear, nothing is sent to the server.
3. Sign in as **admin**. Point out the layout: sidebar grouped by task, pages from later phases marked "Soon",
   search (press `/`), notifications, theme switch.
4. Press `/`, type "users", press Enter: the Users page opens.
5. **Add user** as a Safety Officer. Show the role explanation under the select and the password rule.
6. Switch to dark mode from the top bar.
7. Sign out, sign in as **officer**: the sidebar has no Users or Cameras links. Type `/users` in the address
   bar: "No access".
8. Open http://localhost:8080/docs: every endpoint, with schemas, is documented automatically.
9. Click **Forgot your password?**, request a link, copy it from `docker compose logs api`, set a new password.
