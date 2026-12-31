# 0051 - A right is checked again when its turn comes

Accepted, 2026-12-30. Completes [ADR 0007](0007-sessions-and-tokens.md), [ADR 0017](0017-public-links.md) and
[ADR 0037](0037-copies-and-checks.md). Completed by [ADR 0057](0057-a-copy-in-the-browser.md).

## Context

A request checks who is asking, then waits: for the lock of a project, for a password to be hashed, for a file to arrive. Meanwhile
an administrator may disable the account, or an owner may take someone out of the project. The request then went on with what it had
read before. It was a matter of seconds, but those seconds are the ones when someone is being sent away.

Other doors stayed open for much longer: a session that was in a copy of the database, a link for a new password that nobody
withdrew, a copied cookie that outlived the new password.

## Decision

- **Rights are read again once a request is alone** with what it changes, on fresh data. `services/guard.py` does it for accounts,
  sessions and one-time links, and `rights.check_again` for a project, inside the locks that were already there. Nobody has to think of it:
  taking the lock is enough.
- **A password is hashed outside of the lock**, because it takes a while. The change only goes through if the password that
  was checked is still the one of the account.
- **Whoever secures an account closes the other doors.** A new password, and two-step sign-in when it is turned on, end the other
  sessions and give a new key to the browser that asked. A new password also withdraws the links to choose one.
- **API tokens stay, and people are told.** Scripts would stop without a word otherwise. The interface and the documentation say to look
  at them. The tokens of a disabled account do nothing, and a new role takes the rights over the instance away from those that had them.
- **A copy of the database holds no session and no one-time link.** An older copy that is put back signs everyone out.
- **A key in an address opens one thing.** The key of a public link with a password travels in a header. An address stays in the history of a
  browser and in the logs of a proxy, so each file and each photo has a key of its own there.

## Consequences

- One lock for all accounts: two people who sign in at once wait for each other, for a few milliseconds. Hashing is not in it.
- After a copy was put back, everyone signs in again. What was withdrawn since, such as a token or a role, is back, and
  [the page about copies](../backup.md#get-it-back) says to look at it.
- A long upload whose sender lost their rights is refused at its end, and not before.

## Alternatives

- **Reading the rights again in each route**: the one that forgets it is the hole. The lock is a place that nobody can go around.
- **Ending the tokens with the password**: safer for the few who had one stolen, and a silent failure for everyone else.
- **Transactions that fail when something changed**: SQLite has one writer at a time, and each caller would have to try again.
