# GradRadar contributor guide

## Read when needed

- [README.md](README.md): Read when you need the product overview or current
  user-facing features.
- [docs/system-design.md](docs/system-design.md): Read when changing the data
  model, ingestion flow, API, or product scope. Check the code before relying on
  older design decisions.
- [docs/project-structure.md](docs/project-structure.md): Read when locating
  code or adding a project folder.
- [docs/development.md](docs/development.md): Read when setting up the project,
  running checks, or changing the production ingestion worker.
- [docs/frontend-testing.md](docs/frontend-testing.md): Read when testing
  frontend changes in a browser; it gives the steps and commands.
- [docs/contributor-reference.md](docs/contributor-reference.md): Read when
  writing code or tests, or preparing a commit; it has coding and commit
  practices.

## Repository layout

- Top-level folders: `.github/workflows/` holds CI, Railway IaC automation, and
  manual ingestion; `.railway/` holds Railway Infrastructure as Code
  (`railway.ts` and its SDK manifest); `backend/` holds the Python backend
  (`src/`, `tests/`, `pyproject.toml`, `uv.lock`); `docs/` holds project guides
  and `docs/notes/` archived reports; `supabase/` holds database config and
  migrations; `web/` holds the frontend. Document every new top-level project
  folder here.
- Railway runs from the `backend/` root directory and executes
  `python -m app.cli ingest` every 15 minutes in production. The GitHub Actions
  ingestion workflow is manual, not the production schedule. A separate Railway
  cron runs `python -m app.cli deliver-notifications` every five minutes;
  ingestion only queues notifications.

## Development rules

- Use Python 3.13 and `uv` for dependencies, virtual environments, and
  commands. Do not use `pip` or Poetry in this repository.
- Declare dependencies in `backend/pyproject.toml` and commit `backend/uv.lock`
  whenever they change.
- Store local credentials and notification tokens in `backend/.env` (and
  browser-exposed settings in `web/.env`). Never commit `.env` files or secrets.
- Every new feature and behavior-changing bug fix must include focused unit
  tests. Update existing tests when changing established behavior.
- Mock external HTTP calls in tests with `respx`; do not call live sources.

## Checks

- One-time setup after cloning: run `uv --directory backend run pre-commit install`
  (after `uv --directory backend sync` and `npm --prefix web ci`) so git hooks
  enforce checks for both `backend/` (Ruff and Pyright) and `web/` (ESLint,
  Prettier, and `tsc -b`).
- Pre-commit runs checks on staged changes for both `backend/` and `web/`. Run
  `uv --directory backend run pre-commit run --all-files` to check the whole
  repository.
- Never use `git commit --no-verify` or `-n` to bypass failing hooks.
- Run `uv --directory backend run pytest` after a feature, bug fix, refactor,
  test change, or dependency change that can affect application behavior, and
  before opening a pull request. Documentation-only changes do not need tests.

## Commits

Use Conventional Commits with a short summary and a body explaining why the
change was needed.
