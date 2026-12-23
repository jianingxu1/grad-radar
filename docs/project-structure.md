# Project structure

- `.github/workflows/` contains GitHub Actions workflows: `ci.yml` runs backend
  and frontend checks on pull requests and pushes to `main`, `railway-config.yml`
  plans and applies `.railway/` infrastructure changes on pull requests and
  merges, and `ingest.yml` runs GitHub source ingestion when triggered manually.
- `.railway/` contains Railway Infrastructure as Code (`railway.ts`,
  `package.json`, `package-lock.json`) defining the `grad-radar` API and
  `ingest-job-sources` / `telegram-notifications` cron services (environment
  variables remain unmanaged in Railway).
- `backend/` contains the Python backend, tests, and dependency lockfile.
  - `src/app/` contains the application package organized by feature:
    - `main.py` creates the FastAPI app and mounts the feature routers.
    - `cli.py` runs `bootstrap-sources`, `ingest`, and `deliver-notifications`.
    - `core/` holds shared infrastructure: `settings.py`, `logging.py`,
      `database.py`, `db_models.py` (centralized SQLAlchemy ORM tables), and
      `auth.py` (Supabase JWT verification and admin checks).
    - `jobs/` holds job posting schemas, `/health` and `/v1/jobs` routes,
      database queries and upserts (`repository.py`), `parsed.py`,
      `normalization.py`, and `eligibility.py`.
    - `sources/` holds `/v1/sources` and `/v1/me/source-admin` routes and
      schemas, `registry.py` (GitHub tracker definitions and bootstrap),
      `seed_boards.py`, `filters.py`, and per-platform adapters under
      `providers/` (`github_markdown.py`, `greenhouse.py`, `ashby.py`,
      `lever.py`, `oracle.py`, `smartrecruiters.py`).
    - `ingestion/` holds the GitHub (`github.py`) and company-board
      (`boards.py`) ingestion pipelines.
    - `notifications/` holds `/v1/me/notification-settings`, `/v1/me/telegram/*`,
      and `/v1/integrations/telegram/webhook` routes and schemas, outbox/delivery
      logic (`service.py`), and the Telegram Bot API client (`telegram.py`).
  - `tests/` mirrors `src/app/` (`core/`, `jobs/`, `sources/`, `ingestion/`,
    `notifications/`, plus `integration/` and `fixtures/`).
  - `pyproject.toml`, `uv.lock`, `pyrightconfig.json`, and `.python-version`
    configure Python dependencies and static checks.
  - `.env.example` lists backend and shared settings.
- `docs/` contains living project guides (`system-design.md`, `development.md`,
  `project-structure.md`, `frontend-testing.md`, `contributor-reference.md`).
  `docs/notes/` stores dated point-in-time audit and investigation reports.
- `supabase/` contains local Supabase config and SQL migrations. The migrations
  define the job posting, source, and Telegram notification tables.
- `web/` contains the Vite, React, and TypeScript frontend.
  - `src/App.tsx` is a thin shell for routing, authentication, and page layout.
  - `src/components/` contains shared UI primitives (`PageShell.tsx`,
    `Pagination.tsx`).
  - `src/lib/` contains non-UI utilities and clients (`api.ts`, `supabase.ts`,
    `format.ts`) and their tests.
  - `src/pages/` contains route-level pages (`FaqPage.tsx`, `SourcesPage.tsx`,
    `NotificationSettingsPage.tsx`) and `src/pages/jobs/` (`JobsPage.tsx`,
    `FeedHeader.tsx`, `FeedFilters.tsx`, `JobFeed.tsx`, `filterState.ts`, and
    `JobsPage.test.tsx`).
  - `src/types/` holds ambient TypeScript declarations (`google.d.ts`).
  - `public/` stores logo and icon assets.
  - `vercel.json` rewrites SPA routes to `index.html`.
  - `package.json`, `package-lock.json`, and `.env.example` configure frontend
    dependencies and browser-exposed settings.
- `.pre-commit-config.yaml` configures Ruff and Pyright pre-commit hooks for
  `backend/`. Never commit real `.env` files.
