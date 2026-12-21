# 0006 - The interface only uses the public API

Accepted, 2026-12-21

## Context

Users want to automate things: upload a file from a script, read a project from another tool.

## Decision

Everything goes through `/api/v1`, described by OpenAPI. The interface has no private route.
Errors have one shape: a stable code, an English message for developers, and the invalid fields.
The interface translates the code.

## Consequences

- One surface to secure, test and document. Whatever the interface does, a script can do.
- `docs/openapi.json` is committed: a test fails when it no longer matches the code, and a change
  of the API is visible in review.
- Validation errors never repeat the rejected value, which may be a password.
- The interactive documentation bundled with FastAPI is off: it loads scripts from a CDN.

## Alternatives

- **Server-side rendering with private routes**: a second surface to protect.
