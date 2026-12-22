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

The cookie is `Secure` whenever the connection uses HTTPS, directly or through a proxy that says so
with `X-Forwarded-Proto`. That header is believed from anyone, because lying about it only changes
the sender's own cookie: an HTTPS proxy then works without any setting. `X-Forwarded-For`, which
decides whose attempts are counted, is only believed from the proxies listed in the settings. Over
plain HTTP, common on a home network, signing in still works and administrators see a permanent
warning.

There is no `Strict-Transport-Security` header. A browser applies it to every port of a machine, for as long
as it says: on a server that also offers something in plain HTTP under the same name, that something would
stop answering. Whoever has a name of its own for Slicebook can add it in the proxy.

A token cannot change passwords, tokens or two-step sign-in, whatever its scope: a stolen token must
not open more doors. For the same reason, even one with the `admin` scope can only read the accounts and
withdraw links: inviting people, changing their role or resetting a password takes a browser.

## Consequences

- Both can be revoked immediately, because the server knows them.
- A `Secure` cookie on every install would have made signing in fail silently over HTTP.
- The first account needs a setup code printed in the container logs. Otherwise, whoever reaches
  a new instance first would own it.
- Attempts are limited in memory: 5 failures lock a username for 15 minutes, whether it exists or
  not, and an address can check 20 secrets a minute. A restart forgets them. Someone can therefore
  lock an account out from signing in, but not the browsers already signed in.

## Alternatives

- **JWT everywhere**: cannot be revoked without keeping a list on the server, which removes
  their only advantage.
