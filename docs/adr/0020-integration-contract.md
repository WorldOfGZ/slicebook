# 0020 - Integrations answer questions, and never decide

Accepted, 2026-12-22. What it says of telling Spoolman what was used is *Superseded* by [ADR 0028](0028-spools-are-read.md).

## Context

[ADR 0005](0005-built-in-integrations.md) puts integrations in the repository, switched on in the
interface. Spoolman and costs are the first ones: the contract has to be written, with what happens
when the other side does not answer.

## Decision

- An integration is a folder: `manifest.toml` says what it can do and whether it talks to something
  else, `integration.py` holds its settings (a Pydantic model) and its code, `locales/` its texts. The
  interface makes the form from the settings. The code is imported once it is switched on.
- **A capability is a question that the application asks**: "which spools are at hand", "what does this
  cost". An integration sees neither the database, nor the accounts, nor the projects. The core asks,
  keeps the answer and shows it. A new kind of question is a class in `integrations/contract.py`.
- **Nothing is counted on its own** ([ADR 0012](0012-optional-print-journal.md)). Filament is taken from
  a spool when someone writes a print down, and picks that spool. A spool is proposed when a single one
  has the material and the colour of the file.
- **A failure stays inside.** The state of an integration is shown in the settings, and the rest goes on:
  a print is written down without waiting for Spoolman.
- **Never twice.** What Spoolman was told is saved with the print before it is sent. Refused or
  unreachable, it is told later. When the connection is cut before the answer, nobody knows: the print
  says so, and people look. A correction only sends the difference.
- A print keeps the name and the price of its spools, and its cost. Prices change, not the past.
- Requests only go to the address that an administrator typed, without following it elsewhere, with a
  limit of time and of size. Passwords are encrypted, never given back by the API, and forgotten when the
  address changes.
- Costs work without Spoolman, with a usual price for a kilogram.

## Consequences

- An address on the home network is what most people need, so nothing is refused by its number: an
  administrator can make the server ask any machine it reaches.
- Deleting a print gives nothing back to its spools: the filament was used.
- Every integration is optional, and so is each question: without an answer, the application does not show
  what depends on it. The core never names one: Spoolman is only the first source of spools, and another
  manager with an API is one more folder.
- Each spool of a print keeps the integration that knows it, since the same number is another spool
  elsewhere. After a change of manager, the prints of before stay as they are, and are never counted in the
  new one.
- The page that shows the spools on their shelves only knows the contract. What a manager does not say, such
  as a place, the weight of a new spool or a page to open, is left out.
- Only one integration answers a given question. Two sources of spools at once would need a choice.

## Alternatives

- **Events that integrations listen to**: freer, but each one would then decide what to do of a print, and
  the rule of ADR 0012 would depend on all of them.
- **Reading the spools again for each page**: always right, but slow, and empty when Spoolman sleeps.
