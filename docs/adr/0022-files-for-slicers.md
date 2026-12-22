# 0022 - A slicer fetches a file at an address that lasts a few minutes

Accepted, 2026-12-22

## Context

What follows looking at a file is opening it in a slicer. Downloading it, finding it and opening it by
hand takes three steps. Slicers register an address of their own, such as `orcaslicer://open?file=...`,
which sites of models use: the slicer then downloads the file by itself. It has no session, and a proxy
may ask everyone to sign in.

## Decision

- **An address for one version, for 5 minutes**, made when someone clicks: `/s/open/<secret>/<name>`. It
  can be asked several times, since slicers ask by ranges and try again. It stops at once when the account
  that made it loses the project.
- **Under `/s/`** ([ADR 0008](0008-public-routes-under-s.md)): a proxy with its own sign-in lets it
  through, and the log only says `/s/[token]`.
- **Only in memory.** The database and the activity log know nothing of it, and a restart forgets it.
- The address starts like the one in the address bar: it is the one that this computer reaches. Plain HTTP
  at home works.
- **Each browser keeps the list of its slicers**, because no browser tells which programs exist, and
  because it says something of a computer. The one that wrote the file comes first, then the last used.
- The file is the original, with the name of its version in plain letters: some slicers read no others.
- Phones and tablets have no slicer, and keep a button that downloads.

| Slicer | Scheme | Accepts |
| --- | --- | --- |
| Snapmaker Orca | `snapmaker-orca://open?file=` | 3MF, STL, OBJ, STEP, from anywhere |
| OrcaSlicer | `orcaslicer://open?file=` | The same |
| Cura | `cura://open?file=` | 3MF, STL, OBJ, from anywhere |
| Bambu Studio | `bambustudio://open?file=`, on a Mac `bambustudioopen://` | 3MF, up to 500 MB, after a question |
| ElegooSlicer | `elegooslicer://open?file=` | 3MF |
| QIDI Studio | `qidistudio://open?file=` | 3MF, after a question |
| PrusaSlicer | `prusaslicer://open?file=` | Only Printables and Thingiverse: not offered |

This was read in their source code in December 2026, in `frontend/src/slicers.ts`.

## Consequences

- Whoever gets hold of the address has 5 minutes to download that file.
- Nothing says whether a slicer opened. The page says what to check, and downloading stays one click away.
- A slicer may keep a copy of what it downloads, in a folder of its own.
- A slicer that changes its scheme has to be corrected here.

## Alternatives

- **The cookie of the session in the address**: it opens everything, for 30 days.
- **An API token in the address**: the same, and people would have to make one.
- **A public link** ([ADR 0017](0017-public-links.md)): it lasts, is meant for visitors, and gives a cleaned
  copy in place of the file.
- **A program to install next to the browser**: one more thing to trust and to update.
