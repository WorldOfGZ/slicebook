# 0023 - New versions are asked of GitHub, after a yes

Accepted, 2026-12-22

## Context

People who host an application themselves have to know that a new version exists, and above all what it
asks of them. An update that breaks something is remembered longer than ten that do not. Asking is an
outgoing call, though, and [ADR 0011](0011-privacy-by-design.md) allows none by default.

## Decision

- **Nothing is asked before a yes.** The home page asks administrators once, and says what GitHub learns:
  the IP address of the connection. A switch in Settings > Server changes the answer at any time.
- **The server asks, never the browser**, once a day and at every start, and every hour while there is no
  answer. It says nothing of the instance, not even its version: it compares by itself.
- **One place**: the last release, then `CHANGELOG.md` at its tag, both from `api.github.com`. The answer
  stays in memory. A failure forgets nothing.
- **The changelog is data.** It has a fixed format, a test reads the real one, and it comes in the image:
  what the version in use changed can be read without asking anyone. It is written in English only, and
  shown as text, without HTML.
- **What has to be done before the update comes first**, for every version that was skipped, whichever one
  it comes from.
- **Only administrators are told**, by a label that goes away once it was read, whatever the device.
  After an update, the same label says what is new, except to those who read it before. No window opens by
  itself.
- Nothing updates by itself: the window gives the command.

## Consequences

- An entry under `### Breaking changes` says what to do, not only what changed: it is the first thing people
  read.
- The tag of a version is made before its entries leave `[Unreleased]`. In the file of a tag, they are the
  ones of that version.
- The version in use is only told to administrators, by the API as well.
- A fork, or a test, can look elsewhere with `SLICEBOOK_RELEASES_URL`.

## Alternatives

- **Asked by the browser**: every administrator would tell GitHub that they run Slicebook, and the content
  security policy would need a hole.
- **On by default**, as many applications do: a call that nobody chose.
- **The notes of the GitHub releases**: one request for each version that was skipped, for the same text.
- **Updating from the interface**: it would need to command Docker, that is, the whole machine.
