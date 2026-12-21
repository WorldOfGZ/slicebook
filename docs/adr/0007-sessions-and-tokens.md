# 0007 - Session cookie for the interface, scoped tokens for scripts

Accepted, 2026-12-21

## Context

Two kinds of clients use the same API: browsers, exposed to cross-site attacks, and scripts,
which need long-lived but limited access.

## Decision

- **Interface**: a server-side session in an `HttpOnly`, `SameSite=Lax` cookie, and a CSRF token
  on every write.
- **Scripts**: personal tokens `sb_...`, stored hashed, with scopes (`read`, `write`, `admin`),
  an optional project, an expiry date, and revocation at any time.

The cookie is `Secure` whenever the connection uses HTTPS, directly or through a trusted proxy.
Over plain HTTP, common on a home network, signing in still works and administrators see a
permanent warning.

## Consequences

- Both can be revoked immediately, because the server knows them.
- A `Secure` cookie on every install would have made signing in fail silently over HTTP.
- The first account needs a setup code printed in the container logs. Otherwise, whoever reaches
  a new instance first would own it.

## Alternatives

- **JWT everywhere**: cannot be revoked without keeping a list on the server, which removes
  their only advantage.
