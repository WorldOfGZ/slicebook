# syntax=docker/dockerfile:1.7@sha256:a57df69d0ea827fb7266491f2813635de6f17269be881f696fbfdf2d83dda33e
# Slicebook: one image with the API and both frontends.
#
#   docker build -t slicebook .
#   docker build -t slicebook:e2e --build-arg DEV_UI=1 .   # adds the component gallery
#
# The images that it is made from are named with their fingerprint: docs/dev/dependency-pins.md.

# ---------------------------------------------------------------------------
# Frontends. Built once on the host architecture: the output is the same everywhere.
# ---------------------------------------------------------------------------
FROM --platform=$BUILDPLATFORM node:26-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS frontend
ARG DEV_UI=0
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY frontend/ .
RUN SLICEBOOK_DEV_UI=$DEV_UI npm run build

FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS base

# ---------------------------------------------------------------------------
# Python dependencies, in a virtual environment copied as a whole.
# ---------------------------------------------------------------------------
FROM base AS dependencies
# Without pip: the application never installs anything, and pip brings libraries of its own to patch.
RUN python -m venv --without-pip /venv
COPY backend/requirements.lock .
# Never from its sources: the tools that build a package are not in the lock file.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip --python /venv/bin/python install --disable-pip-version-check --only-binary :all: \
    --require-hashes -r requirements.lock

# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------
FROM base
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=$APP_VERSION \
    PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SLICEBOOK_ENV=production \
    SLICEBOOK_DATA_DIR=/data \
    SLICEBOOK_LIBRARY_DIR=/library \
    PUID=1000 \
    PGID=1000

RUN pip uninstall --yes --root-user-action=ignore pip

WORKDIR /app
COPY --from=dependencies /venv /venv
COPY LICENSE CHANGELOG.md ./
COPY backend/slicebook ./slicebook
COPY backend/migrations ./migrations
COPY --from=frontend /build/frontend/dist ./static
COPY --chmod=755 docker/entrypoint.sh /entrypoint.sh

VOLUME ["/data", "/library"]
EXPOSE 8020
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s --start-interval=2s \
    CMD ["python", "-m", "slicebook.healthcheck"]
ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "-m", "slicebook.serve"]
