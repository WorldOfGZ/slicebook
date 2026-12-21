# 0008 - Public pages confined to `/s/`

Accepted, 2026-12-21

## Context

A share link must work for someone without an account, while everything else stays protected.
Some users put a proxy with its own sign-in in front of the application, others a tunnel, others
nothing at all.

## Decision

Everything a public page needs is under `/s/`: its HTML, scripts, styles and data. It is a
**separate frontend** (`frontend/share/`), built on its own. Nothing outside `/s/` is public,
except the health check.

## Consequences

- Any proxy can open `/s/*` alone and protect the rest. No product is assumed.
- With a single build, shared code would land in `/assets/`, and the page would be blank behind
  such a proxy. `scripts/check-dist.mjs` and an end-to-end test guard against this.
- Visitors do not download the interface, and its code does not tell them how it works.
- An unknown, expired or revoked link gives the same answer: 404 and the same page.
- Tokens never reach the logs, nor another site (`Referrer-Policy: no-referrer`).

## Alternatives

- **A separate subdomain**: cleaner isolation, but every user would need DNS and a certificate
  for it.
