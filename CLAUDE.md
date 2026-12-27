# Working on Slicebook

Self-hosted home for 3D printing projects: files and their versions, parts to print and to buy,
costs, and what is needed to make them again. FastAPI + SQLite backend, Vue 3 frontend, one container.

If `specification.md` exists at the root, read it first: it is the maintainer's working document,
in French. It is not versioned: never add it to git, never quote it in the repository.

## Rules

- **Privacy by Design** ([ADR 0011](docs/adr/0011-privacy-by-design.md)) comes before convenience.
  No telemetry, no third-party asset or call. Never log an address, a token or a file name,
  nor the message of an exception, which often holds one: pass `exc_info` ([ADR 0024](docs/adr/0024-logs-to-show.md)).
  Update `docs/PRIVACY.md` whenever personal data is added or moved.
- **The maintainer is pseudonymous.** Their real name appears nowhere: code, docs, commits.
- **Commit, push or open a pull request only when asked**, on a `<type>/<short-name>` branch,
  never on `main`. Conventional commits, with a `Co-Authored-By` trailer for the assistant.
- **English and plain ASCII punctuation** in code, comments, docs and commits. Texts for users go
  through the language files, English and French at least, never hard-coded.
- **No assumption about the user's infrastructure**: the application must work over plain HTTP on
  a home network, behind any proxy or tunnel, or with nothing in front.
- A decision that changes the architecture gets an ADR in `docs/adr/`.
- **The visual direction is in [docs/DESIGN.md](docs/DESIGN.md).** Use the tokens of
  `frontend/src/styles/tokens.css`, never a raw value. Never settle alone a question of style that
  the document leaves open: show options.

## Layout

| Path | Contents |
| --- | --- |
| `backend/slicebook/api/` | Routes, error body, delivery of the frontends. No business logic. |
| `backend/slicebook/services/` | Business logic. The only layer that writes to the database. |
| `backend/slicebook/core/` | Configuration, database, logging, HTTP hardening. |
| `backend/slicebook/integrations/` | One package per integration. |
| `backend/migrations/` | Alembic. Every migration has a working downgrade. |
| `frontend/src/` | The interface. Components are shown in `/dev/ui`. |
| `frontend/share/` | The public page, built apart and confined to `/s/`. |
| `e2e/` | Playwright, against the built image. |
| `docker/` | Entry point and image checks. |
| `docs/` | For users, then `dev/` and `adr/`. Bold is for texts of the interface, copied as they are. `dev/map.md` leads from a subject to its page and its code. |

Routes import services, never the other way round.

## Commands

From the root, with the virtual environment in `.venv` (see `CONTRIBUTING.md`):

```bash
ruff format . && ruff check . && pyright
python scripts/test_backend.py    # the whole suite in parts. For one file: cd backend && pytest tests/...
python scripts/validate_i18n.py && python scripts/check_docs.py
(cd frontend && npm run lint && npm test && npm run build)
docker build -t slicebook:e2e --build-arg DEV_UI=1 . && sh docker/check.sh slicebook:e2e
python scripts/check_update.py slicebook:e2e    # after a migration: updates every published version
```

After a visible change: `npm run screenshots` in `e2e/` takes the pictures of the documentation again.

After a change to a route or a schema: `python scripts/export_openapi.py`, then
`npm run api:types` in `frontend/`.

A change is finished when all of this passes, the change has tests, the page of `docs/` that explains it
is right, and `CHANGELOG.md` has a line for a feature or a fix. Say which commands were run, and report failures as they are.

## Things that waste time

- **Vitest on Windows**: "failed to find the runner" means that the current directory starts with
  a lower-case drive letter. Use `cd D:\...`, not `d:\...`.
- **pytest turns warnings into errors.** A deprecation in a dependency is a failure to handle.
- `key` is reserved by Vue: the help component takes `topic`.
