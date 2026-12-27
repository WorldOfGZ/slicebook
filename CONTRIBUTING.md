# Contributing

## Setup

You need Python 3.15, Node 24 or later, and Docker for the image.

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install --require-hashes -r backend/requirements-dev.lock
(cd frontend && npm install)
(cd e2e && npm install && npx playwright install chromium webkit)
```

With VS Code, copy `.vscode/settings.json.example` to `.vscode/settings.json`: the tests of the backend and of the interface
then show up in its Testing panel. Those of `e2e/` need the container described [below](#check).

## Run

Two terminals, with the virtual environment active in the first:

```bash
cd backend && python -m slicebook.serve     # API on http://localhost:8020
cd frontend && npm run dev                  # interface on http://localhost:5180
```

Data goes to `data/` and `library/` at the root, both ignored by git. All the components are shown
on <http://localhost:5180/dev/ui>. The first page asks for the setup code that the first terminal
printed.

## Check

The commands are listed in [CLAUDE.md](CLAUDE.md#commands), and CI runs the same ones. `scripts/test_backend.py` runs the tests
of the server in parts, several at once. `pytest`, in `backend/`, runs the same ones, slower. End-to-end tests drive a
container:

```bash
docker build -t slicebook:e2e --build-arg DEV_UI=1 .
docker run --rm -d --name slicebook-e2e -p 8021:8020 slicebook:e2e
(cd e2e && npm test)
docker stop slicebook-e2e
```

The first test installs the instance and creates its administrator. The others use it. They can run
again on the same container.

## Rules

- One subject per pull request, from a `feature/`, `fix/`, `docs/`, `refactor/`, `test/`, `ci/` or
  `chore/` branch. Conventional commits.
- A feature or a fix comes with its tests and a line in `CHANGELOG.md`. The application shows this file to
  administrators: an entry under `### Breaking changes` says what to do before the update.
- Code, comments and documentation are in English, with plain ASCII punctuation: no long dash, curly quote nor ellipsis.
  `python scripts/check_docs.py` names the lines that have one.
- What people see or do differently changes the page that explains it, in [docs/](docs/README.md). There, a button or a
  title of the interface is in bold and written the same way, and examples of code work: tests check both
  (`python scripts/check_docs.py`, `backend/tests/test_docs.py`).
- A new message or line of the logs goes in [docs/messages.md](docs/messages.md), and a new setting, format, limit or command in
  [docs/reference.md](docs/reference.md). The same tests notice most of those that are missing. The answer to a question that comes back goes in
  [docs/questions.md](docs/questions.md). People look there first, and so does the assistant that answers issues.
- A decision in `docs/adr/` keeps its text. What changes how it works goes in the page for users, and what completes it in the line under its title.
- A visible change makes the pictures of the documentation old. `npm run screenshots`, in `e2e/`, with Docker and the packages of `frontend/`, takes
  them all again from the [examples](docs/examples/README.md), and only writes those that changed.
- Texts of the interface live in `frontend/src/locales/`. Adding a language means adding a file.
- Anything that stores or sends personal data updates [docs/PRIVACY.md](docs/PRIVACY.md).
- If an AI tool wrote a meaningful part of the change, say so in the pull request.
