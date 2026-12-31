# 0057 - A copy of the database can be downloaded, with the password typed again

Accepted, 2026-12-31. Completes [ADR 0037](0037-copies-and-checks.md) and [ADR 0051](0051-rights-are-checked-again.md).

## Context

The daily copies stay on the disk of the server, and [ADR 0037](0037-copies-and-checks.md) left out a button to download them: a stolen session would
have been enough to leave with the accounts and their key. People were told to take the copies elsewhere, and given commands for it.

That is easy for whoever set the server up with a terminal. It is not when Slicebook runs in a container inside another machine, on a NAS or behind an
interface that hides the folders. Those people had no copy elsewhere, which is the risk that the copies were made against.

Since then, the interface knows how to ask for the password again before what gives access to others.

## Decision

- **Administrators download the last copy in Settings > Backup.** It is the archive that is on the disk, with the key: without it, the copy would not give
  everything back.
- **The password is asked again**, unless it was typed less than 15 minutes ago. A session that was stolen, or a browser that was left open, is not
  enough.
- **Never with an API token.** A script runs on the server, where the command says where the copy is.
- **The request is a POST**, although nothing changes but the activity log: another site cannot make the browser of an administrator send it.
- **The activity log says who took which copy**, before the first byte leaves.
- **The page says what the file is worth** next to the button. Where to keep it is up to the people who take it.

## Consequences

- Over plain HTTP, the copy crosses the home network without encryption, as the password does. The documentation says it.
- The browser holds the whole archive in memory before it saves it. It weighs a few MB, because files and pictures are not in it.
- The library still has to be copied by another way: the page and the documentation go on saying it.
- A copy that was downloaded escapes the 7 that are kept. What was deleted since stays in it until its owner deletes it.

## Alternatives

- **Encrypt the archive with a password chosen on the spot**: one more secret to lose, on the day when everything else is lost. Tools do it better for those
  who want it.
- **Leave the key out**: two-step sign-in, tokens and the passwords of integrations would not come back, and people would only know it that day.
- **Put a copy back from the interface too**: it replaces the database under a running application. It needs a decision of its own.
