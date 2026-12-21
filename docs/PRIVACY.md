# Privacy

This page is for people who run Slicebook. It lists the personal data the application handles, why,
where, and for how long. Whoever runs an instance is responsible for its data; the project never
receives any.

The principles are in [ADR 0011](adr/0011-privacy-by-design.md). This list describes **what exists
in the code today**, and grows with it.

## Stored by the server

All of it is in `/data`, in the database unless stated otherwise.

| Data | Why | Kept |
| --- | --- | --- |
| Username | Sign in, and tell people apart. No e-mail address and no real name are asked for. | Until the account is deleted |
| Password | Sign in. Only an Argon2id hash is stored. Its strength is worked out in the browser, and neither sent nor stored. | Until it is changed |
| Two-step secret and recovery codes | Check the second step. The secret is encrypted, the codes are stored as fingerprints. | Until two-step sign-in is turned off |
| Sessions: a fingerprint, the date of opening and of last use | Recognise a signed-in browser. Neither its address nor its name is stored. | 30 days after the last use, or until signed out |
| API tokens: a fingerprint, a name, the rights, the dates of creation, expiry and last use (to the day) | Let a script in, and show which ones still serve | Until revoked, or the account is deleted |
| One-time links: a fingerprint, their purpose | Invite someone, or replace a forgotten password | Until used or revoked, 7 days at most for an invitation and 1 day for a password |
| Activity log: action, account, date, **address of the client** | Notice an intrusion. Only administrators see it. | 90 days, adjustable in Settings > Server |
| Setup code, in `/data/setup-code` | Prove who owns a new instance | Until the first account is created |

A username typed wrongly at sign-in is not recorded: people sometimes type their password there.

Addresses are also held in memory for a few minutes, to limit attempts and requests.

### Export and deletion

In Settings > Account, each person can download everything the instance knows about them, and
delete their account. Deletion removes the account, its sessions, tokens and links. Entries of the
activity log lose the name, the address and the details, and only say that something happened.

## Stored in the browser

| Data | Key | Why | Kept |
| --- | --- | --- | --- |
| Session | Cookie `slicebook_session` | Stay signed in. Out of reach of scripts, never sent to another site. | 30 days after the last visit, or until signed out |
| Theme | `slicebook.theme` | Remember the choice. Never sent to the server. | Until changed back to automatic |
| Language | `slicebook.locale` | Remember the choice. Never sent to the server. | Until the browser data is cleared |

The cookie is only set by signing in. The public pages under `/s/` store nothing at all.

## Logs

Each request is logged to the container output: method, path, status, duration. Client addresses,
query strings, usernames and browser names are not. A share link appears as `/s/[token]`. The secret
of a one-time link comes after a `#`, which browsers never send: it appears in no log, not even
those of a proxy. How long logs are kept depends on your container runtime.

The setup code is the only secret ever written there. It is worth nothing once the first account
exists.

A proxy in front of Slicebook has its own logs, which usually do contain addresses and full share
links.

## Sent elsewhere

Nothing. The interface and the public pages load no font, script or image from another site. The QR
code of two-step sign-in is drawn by the browser.
