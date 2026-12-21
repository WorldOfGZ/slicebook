# Security

## Report a vulnerability

Use [a private report on GitHub](https://github.com/WorldOfGZ/slicebook/security/advisories/new),
not a public issue. Describe what an attacker can do and how to reproduce it. Leave out real
tokens, share links and personal files.

There is no release yet. Once there is, only the latest one receives fixes.

## Model

Slicebook is meant to be reachable from the internet, but does not require it.

- Everything needs an account, except the pages under `/s/` and the health check.
- Nothing is loaded from another site, and the content security policy forbids it.
- The container runs as an ordinary user, without any privilege and with a read-only system.
- Uploaded files are untrusted: their name, type, size and content are checked.

Whoever can read the `/data` volume can read everything, encryption keys included. Protect it as
you would the instance itself.
