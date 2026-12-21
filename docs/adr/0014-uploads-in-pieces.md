# 0014 - Files arrive in pieces, and join the library whole

Accepted, 2026-12-21

## Context

A sliced plate easily weighs hundreds of megabytes. Proxies and tunnels refuse large requests, each
with a limit of its own, and a phone loses its connection. The library may be a slow network share,
which can also be full or not mounted.

## Decision

- A file is announced, sent in pieces, then turned into a version or a photo. The interface starts
  with pieces of 8 MB and halves them whenever something answers 413. Nobody has to configure it.
- The pieces gather in `/data/uploads`, on the local disk. A piece that does not start where the
  last one ended is ignored, and the answer says where to go on.
- The complete file is copied to `/library/.incoming`, where its hash is worked out, then renamed to
  its place. The library never shows half a file.
- The version takes the identifier of the upload: asking twice, after a lost answer, adds it once.
- An empty `/library` with projects in the database means that the share is not mounted. Files are
  then neither written nor deleted.

## Consequences

- `/data` needs room for the files being sent. The room on both disks is checked first.
- An upload that stops can go on for a day, then it is deleted.
- Every request but a piece is limited to 2 MB, before anyone has to be signed in.

## Alternatives

- **One request per file**: simpler, but fails behind most proxies beyond 1 to 100 MB.
- **The tus protocol**: made for this, but needs a library on both sides for what takes a hundred
  lines here.
