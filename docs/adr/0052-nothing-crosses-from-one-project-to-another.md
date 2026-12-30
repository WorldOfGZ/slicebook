# 0052 - Nothing goes from one project to another without a word

Accepted, 2026-12-30. Completes [ADR 0029](0029-jobs-nobody-knows.md), [ADR 0034](0034-files-that-wait.md),
[ADR 0037](0037-copies-and-checks.md) and [ADR 0048](0048-one-list-of-supplies.md).

## Context

A project that someone does not see does not exist for them. Yet Slicebook works on all of them at once: it recognises a print among
all the files, says that a content is already somewhere, shares the prices of the supplies, and puts a library back in order. The
audit of December 2026 found places where that knowledge came out, or where a file went to the wrong people.

## Decision

- **A file To sort is never led to a project that someone else made**, not even when it is the only one that fits. Anyone can let others into a
  project with a well-chosen name, and read what they send there. It stays in the list of choices, which says who made it: someone else.
- **Shared files are only for the page that opened with them.** Any site can send a form to the address where a phone shares files. The script of
  the browser makes a key for each share and writes it in the address of the page that opens, which no other site can read. Without the
  key, it gives nothing. A page that is not the installed application asks for the files all the same, and drops them.
- **A token limited to one project gets answers about that project only**: whether a content is known, the last spools and the last
  printer, the jobs that can be written down. It adds an article that exists to its project, and cannot change its price.
- **The name of a folder is for administrators.** `vase-2` says that another project is called "vase". Exports and the archive of a public
  link have the title of the project instead.
- **A copy that is put back takes nothing from another project.** A folder that was given to another one meanwhile stays there, and the
  project of the copy gets another name. A photo has no fingerprint, so it is only taken back near its project or in the
  trash, with the size that it had.
- **A job that Slicebook recognised in the project of someone else is still not asked about.** A member can tell from it that the printer works for a
  project that they do not see: neither which one, nor whose. Asking them would end in a refusal, which says the same, or in a print
  that goes to the wrong project.

## Consequences

- People who work together on a project choose it by hand for a file **To sort**, unless they made it.
- A site that is opened inside the window of the installed application can still put a file in the list of the person in front of it. Nobody
  else sees it, and it goes nowhere without a click. Links of projects open in the browser, and not there.
- After an update, the first share may ask to be done again: the script of the version before knows nothing of the key.

## Alternatives

- **Asking before each shared file is sent**: one more tap each time, for a list that is itself a place to choose.
- **Hiding the choice of the projects of others**: people who are let into a project are there to add files to it.
- **Telling a member that a job is unknown when its project is hidden**: the button next to it would then refuse without a reason.
