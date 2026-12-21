# Privacy

This page is for people who run Slicebook. It lists the personal data the application handles, why,
where, and for how long. Whoever runs an instance is responsible for its data; the project never
receives any.

The principles are in [ADR 0011](adr/0011-privacy-by-design.md). This list describes **what exists
in the code today**, and grows with it.

## Stored by the server

Nothing yet: there are no accounts and no files. The database only holds settings.

## Stored in the browser

| Data | Key | Why | Kept |
| --- | --- | --- | --- |
| Theme | `slicebook.theme` | Remember the choice. Never sent to the server. | Until changed back to automatic |
| Language | `slicebook.locale` | Remember the choice. Never sent to the server. | Until the browser data is cleared |

No cookie is set. The public pages under `/s/` store nothing at all.

## Logs

Each request is logged to the container output: method, path, status, duration. Client addresses,
query strings and browser names are not. A share link appears as `/s/[token]`. How long logs are
kept depends on your container runtime.

A proxy in front of Slicebook has its own logs, which usually do contain addresses and full links.

## Sent elsewhere

Nothing. The interface and the public pages load no font, script or image from another site.
