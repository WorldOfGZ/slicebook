# 0012 - The print journal is optional and never automatic

Accepted, 2026-12-21. Completed by [ADR 0029](0029-jobs-nobody-knows.md), where people say which project a job comes from, and by
[ADR 0045](0045-what-to-print-next.md), a list of what to print.

## Context

The goal is to manage the files that matter, not to record everything a printer does. Other tools
already do that. An automatic journal fills with calibration cubes, and becomes a log of
someone's days.

## Decision

A print is written down when its owner wants to. It belongs to a project. The version, the plate
and the printer are optional. When an integration recognises a file of Slicebook on a printer, it
offers to write the print down at the end. It never does so on its own, and a job that matches no
file leaves no trace. The journal can be switched off.

## Consequences

- A print keeps the name and the number of its version, even when the version is erased.
- Only the result is asked. The file gives the time, the weight and the printer, which people correct
  when it went otherwise.
- Switching the journal off hides what was written, and does not delete it.
- Projects and files come first on the home page. Prints only appear for those who use them.
- Statistics describe what was written down, and the interface says so.
- There is no list of unmatched jobs to sort.

## Alternatives

- **One print per job, automatically**: complete, but noisy, and contrary to ADR 0011.
