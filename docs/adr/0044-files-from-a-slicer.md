# 0044 - A slicer sends files as it would to OctoPrint

Accepted, 2026-12-26. Completed by [ADR 0050](0050-what-comes-from-outside-is-bounded.md).

## Context

What a print takes, what it costs and what it looks like come from the sliced file, and people had to export it, find it and add it by
hand. Few do. OrcaSlicer and those that come from the same family can send a file to a printer that runs OctoPrint: they ask `GET
/api/version`, then `POST /api/files/local` with the whole file in a form, and a key in `X-Api-Key`. This was read in their source code in
December 2026.

## Decision

- **Slicebook answers these two requests, and no other one of OctoPrint.** It says that it is Slicebook, and does not pretend to be
  a printer.
- **Under `/s/send/`** ([ADR 0008](0008-public-routes-under-s.md)). Slicers accept an address with a path, and add their own to it. A proxy
  with its own sign-in lets `/s/` through already. Nothing is added next to `/api/v1`, which keeps its own rules.
- **A token of its own kind.** `send` lets a slicer send files, and does not even let it read a title: a slicer keeps its keys in a plain
  file, and its settings are copied from one computer to another. Tokens that can write work as well.
- **The session of a browser does not count there**: a page of another site can send a form.
- **People still decide where a file goes** ([ADR 0034](0034-files-that-wait.md)). It waits with the project that its name leads
  to. A token that is limited to a project is that decision, made once: its files go in by themselves, as the next version of
  the file that has the same name without what slicers add to it, or as a new file.
- **A request to print is refused**, file included, with a sentence that the slicer shows
  ([ADR 0021](0021-printers-are-read.md)).
- **The file goes to the disk while it arrives**, never whole in memory, and joins the library once it is complete
  ([ADR 0014](0014-uploads-in-pieces.md)). What is around it in the form is read by about a hundred lines of our own, tested with a
  form that is cut everywhere.
- Refusals are plain sentences there, since slicers show the whole answer.

## Consequences

- One connection carries the whole file: a proxy that limits the size of a request can refuse it. The pieces of the interface have no such limit.
- A slicer has one address for each printer. Whoever already sends to a real printer keeps a second printer in the slicer, for Slicebook.
- Not every slicer can. Read in their code in December 2026: OrcaSlicer 2.5.4 can, once **Use 3rd-party print host** is ticked for a Bambu Lab
  printer. PrusaSlicer 2.9.8 can. Bambu Studio 2.9.2 can with printers of other brands only. Snapmaker Orca 2.4.3 and 2.5.0 beta hide the
  connection of a U1, and send its files to the printer alone, whatever its profile says.
- Each slicer has its own words for the same buttons, also in French. The window that sets one up repeats them, in
  `frontend/src/slicers.ts` and the language files: a slicer that changes them has to be corrected there.
- The same content sent twice to a project is added once: nobody is there to be asked.
- The sentences of the refusals are in English: a slicer does not say which language it speaks.

## Alternatives

- **At the root, `/api/version`**: the address is shorter, but it would be the only thing without a session outside of `/s/`.
- **A folder watched on the server**: people would need a share of it on their computer.
- **A script that the slicer runs after slicing**: one more thing to install on each computer, and it does not know the name of the file.
- **To pass the file on to the printer**: Slicebook commands no printer.
- **A library for forms**: one more dependency to follow, for one form that always has the same shape.
