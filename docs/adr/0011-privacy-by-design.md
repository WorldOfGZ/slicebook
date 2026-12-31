# 0011 - Privacy by Design

Accepted, 2026-12-21.
Completed by [ADR 0030](0030-settings-of-prints.md), [ADR 0047](0047-an-administrator-allows-sharing.md) and [ADR 0056](0056-binary-movements.md).

## Context

Files, photos and printers say a lot about the people who use them: where they live, when they
are home, which accounts they have. A photo taken with a phone carries its position. Bambu Studio
writes the account identifier (`DesignerUserId`) and the dates in every 3MF it saves. OrcaSlicer
deliberately leaves them empty.

## Decision

Slicebook knows only what it is given, and tells no one.

1. **No outgoing call by default.** No telemetry, no font or script from elsewhere. The update
   check is off until someone turns it on. Integrations only contact the address entered.
2. **Clean on the way in.** Metadata of photos is removed before they are written to disk.
3. **Clean on the way out.** A file downloaded through a public link is a copy without account
   identifiers, author or dates. The interface shows what the original contains.
4. **Private until shared.** Nothing is public by default, and a public page never mentions
   prints or printers.
5. **Collect less.** The state of printers is displayed, not stored. Logs hold no address, no
   file name and no share token.
6. **Forget.** Audit entries expire. An account can be exported and deleted, completely.

## Consequences

- [docs/PRIVACY.md](../PRIVACY.md) lists every piece of personal data, why it is there and for how
  long. A change that adds one updates it.
- The content security policy forbids every other origin, and end-to-end tests fail if a page
  contacts one.
- Diagnosing a problem relies on what users choose to send: logs are deliberately discreet.

## Alternatives

- **Compliance added later**: what has been collected and shared cannot be taken back.
