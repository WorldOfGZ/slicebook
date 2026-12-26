# 0047 - An administrator allows public links, once for the instance

Accepted, 2026-12-26. Completes [ADR 0011](0011-privacy-by-design.md) and [ADR 0017](0017-public-links.md).

## Context

A public link publishes what an instance holds. Any owner of a project could make one, on an instance that belongs to someone else, and
the one who answers for it was never asked. Visitors, and people who are invited, could not tell who runs the site they are on, nor
who to write to about their data.

Links exist already on the instances in use. They must not stop because of an update.

## Decision

- **Nobody creates a link until an administrator allows it**, once, for the whole instance. The server refuses it, not only the button.
- **Three states: not asked yet, allowed, stopped.** As long as nobody answered, the links that are there go on working, and no new one is
  made. That is how an update changes nothing for visitors.
- **Stopping stops every link at once**, with the same answer as an unknown one. Nothing is deleted: allowing sharing again
  brings them back. Stopping is what one does in a hurry, so it asks nothing first.
- **Share stays where it is, greyed, and says why.** It leads an administrator to the setting, and tells the others to ask one.
- **The window that allows it asks who to contact**, and accepts an empty answer. The text is free: a name, an address, a
  phone number. Slicebook writes to nobody, and checks nothing. It is shown at the bottom of public pages, on invitations and in every account.
- Allowing, stopping and changing the contact are in the activity log, as every setting.

## Consequences

- The first link of a new instance takes one more step, for an administrator only.
- After the update, a member who shares often has to wait for an administrator.
- What is typed in the contact is public as soon as a link exists. The window says where it is shown.
- The public API answers 409 with `sharing_off` when a link is asked for too early. A script that makes links has to expect it.

## Alternatives

- **Allowed by default, with a way to stop**: nobody looks for a setting that they do not know.
- **An answer from each administrator, or for each project**: several people to ask for one decision that belongs to the instance.
- **A contact that has to be filled in**: at home, nobody has anything to put there, and people would type anything.
- **Stopping the links that exist until someone answers**: safer on paper, but links sent to other people would break on the day of an
  update, without anyone having asked for it.
