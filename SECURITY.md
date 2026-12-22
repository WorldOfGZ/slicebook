# Security

## Report a vulnerability

Use [a private report on GitHub](https://github.com/WorldOfGZ/slicebook/security/advisories/new),
not a public issue. Describe what an attacker can do and how to reproduce it. Leave out real
tokens, share links and personal files.

There is no release yet. Once there is, only the latest one receives fixes.

## Model

Slicebook is meant to be reachable from the internet, but does not require it.

- Everything needs an account, except the pages under `/s/` and the health check. The first account
  needs the setup code of the container logs.
- Passwords have 8 characters at least and are hashed with Argon2id. Whoever chooses one sees how
  strong it is; a weak one is not refused. Two-step sign-in is available to everyone, and repeated
  failures lock a username for 15 minutes.
- Sessions, tokens and links can be revoked at any time, and are only stored as fingerprints.
- Sign-ins and changes to accounts and settings are written to a log that administrators can read.
- Nothing is loaded from another site, and the content security policy forbids it.
- The container runs as an ordinary user, without any privilege and with a read-only system.
- A project is only visible to its people and to administrators. For anyone else it does not exist.
  A token can be limited to one project.
- Public links hold a random secret, last 30 days by default, and give copies of files without
  personal data. One that does not work answers exactly like one that never existed.
- Uploaded files are not trusted: names are rewritten, every path is checked, sizes are limited, and
  recognisable formats must match their extension. Files are always downloaded, never opened as a
  page of the site. Sliced files are read by a process of its own, with little memory and time. Notes cannot contain HTML, scripts or pictures from elsewhere.

If Slicebook is reachable from the internet, put HTTPS in front of it. If a proxy provides it, add
its address in Settings > Server: without it, every visitor seems to come from the proxy, and they
share the same limit of attempts.

Whoever can read the `/data` volume can read everything, encryption keys included. Protect it as
you would the instance itself.
