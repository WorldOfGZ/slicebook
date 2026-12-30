# 0017 - Public links give cleaned copies, and one answer when they fail

Accepted, 2026-12-22. Completed by [ADR 0047](0047-an-administrator-allows-sharing.md): an administrator allows public links first,
and by [ADR 0051](0051-rights-are-checked-again.md): each file has a key of its own.

## Context

Sharing a project is the one time its data leaves the instance on purpose. Files made by slicers name
an account, folders of a computer, sometimes the address and the key of a printer. A link travels
further than the person it was made for, and its address alone must not teach anything.

## Decision

- Only the owners of a project create links, to the whole project or to one version. A link lasts 30
  days unless they choose otherwise, and can have a password and a number of downloads.
- The address holds a random secret, stored as a fingerprint: it is shown once.
- **Every link that does not work gives the same answer**: unknown, expired, withdrawn, used up, or
  whose project is in the trash. Same status, same body, same headers.
- **The public page says nothing about people nor habits**: no account, date, version comment, old
  version, print nor printer. Identifiers are made for each link, since ours tell when they were made.
- **Files are given as cleaned copies**, made when they are first asked for, in a process of its own
  with little memory and time, and deleted after a week. The original is never touched. If the
  cleaning fails, the file is not given. Photos sent among the files are cleaned too, since 0.4: they carry the place where they were
  taken.
- Formats that cannot be cleaned, such as a PDF, are given as they are. The window that creates the
  link names them first: we tell, the owner decides.
- **Nothing is stored on the visitor's device.** The password is exchanged for a key, valid for 12
  hours, that the page keeps in memory and adds to its addresses.

## Consequences

- A cleaned copy does not have the fingerprint (SHA-256) of the original.
- A visitor who reloads the page types the password again.
- The number of downloads is a courtesy, not a protection: whoever sees an object on the page has
  already received it.
- A link created from the address of a home network only works there. The window says so.
- The links that someone created are withdrawn when their account is deleted. They stop working while who
  made them is disabled, or does not own the project any more, and come back with their rights.
- When the cleaning removes something more, the copies made before are not given any more.

## Alternatives

- **Cleaning files when they arrive**: the original would be lost, and with it what its owner needs.
- **A cookie after the password**: one more thing on the device of someone who asked for nothing.
- **Telling that a link has expired**: friendlier, but it confirms that the link existed.
