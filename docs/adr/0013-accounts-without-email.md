# 0013 - Accounts without an e-mail address

Accepted, 2026-12-21

## Context

Most applications ask for an e-mail address, to sign in and to recover a password. Slicebook sends
no e-mail: a mail server is one more thing to configure, and an outside service to trust. An
address that nothing uses is personal data collected for nothing (ADR 0011).

## Decision

- An account has a **username** and nothing else that identifies a person. It may be a pseudonym.
- **Invitations and forgotten passwords** go through one-time links that an administrator creates
  and passes on however they like. An invitation lasts 7 days, a password link 1 day.
- The secret of a link comes after a `#`. Browsers do not send that part, so it reaches no log. The
  page sends it in the body of a request, and removes it from the address bar.
- An administrator who is locked out runs a command in the container, which prints such a link:
  `docker exec slicebook python -m slicebook new-password [username] [--two-step-off]`. `two-step-off [username]` is for a
  phone that was lost with its recovery codes. The sign-in page shows both: whoever can run them owns the server.

## Consequences

- Nothing to configure before inviting someone, and no address to leak.
- Someone who forgets their password depends on an administrator. For a household or a small
  group, that is a message away.
- Whoever can run commands in the container can open any account. They can already read `/data`.
- Notifications, if they come one day, will need another channel.

## Alternatives

- **Optional e-mail address with SMTP settings**: more code, more settings and more data, for
  something a link does as well at this scale. It can still be added later.
- **Security questions**: weak, and very personal.
