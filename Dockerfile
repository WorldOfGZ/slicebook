# syntax=docker/dockerfile:1.7
# Slicebook: one image with the API and both frontends.
#
#   docker build -t slicebook .
#   docker build -t slicebook:e2e --build-arg DEV_UI=1 .   # adds the component gallery

# ---------------------------------------------------------------------------
# Frontends. Built once on the host architecture: the output is the same everywhere.
# ---------------------------------------------------------------------------
FROM --platform=$BUILDPLATFORM node:26-alpine AS frontend
ARG DEV_UI=0
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY frontend/ .
RUN SLICEBOOK_DEV_UI=$DEV_UI npm run build

# ---------------------------------------------------------------------------
# Python dependencies, in a virtual environment copied as a whole.
# ---------------------------------------------------------------------------
FROM python:3.15-slim AS dependencies
# Without pip: the application never installs anything, and pip brings libraries of its own to patch.
RUN python -m venv --without-pip /venv
COPY backend/requirements.lock .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip --python /venv/bin/python install --disable-pip-version-check --require-hashes -r requirements.lock

# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------
FROM python:3.15-slim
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
