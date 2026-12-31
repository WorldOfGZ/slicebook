# 0030 - The settings of a print are read, compared, and shared without names

Accepted, 2026-12-23. Completes [ADR 0011](0011-privacy-by-design.md). Completed by [ADR 0053](0053-done-by-hand.md) and
[ADR 0054](0054-files-of-cura.md).

## Context

A sliced file holds hundreds of settings. Slicebook read three of them: the height of the layers, the nozzle and the printer. To
print again, or to know why the second version holds better than the first one, everyone had to open both in a slicer and look for
the difference.

Each slicer has its own words. `wall_loops` for some is `perimeters` for others, and a list is not written the same way in a
project and in a G-code. Their number grows with each release.

Among those settings are the names of profiles. People make their own, and name them after themselves, their workshop or their
printer. The public copies of ADR 0011 still held them.

## Decision

- **About twenty settings get a common word**, whichever slicer wrote the file: walls, infill, supports, temperatures and so on.
  They are kept with the details of the version, like its time and its weight. Four of them are always in sight: layer, walls,
  infill, supports. The others are in a window.
- **What departs from the official profile is marked**, when the slicer says it. OrcaSlicer, Bambu Studio and their relatives do.
  PrusaSlicer does not, and nothing is marked then. A changed setting that has no common word is listed as the slicer writes it.
- **A comparison looks at all the settings**, those without a common word included. Both files are read again when someone asks,
  in a process of its own, and nothing of it is kept. Only what changed is shown, then a sentence says that the rest is the same.
  That sentence never shows when nobody could check it: a file that cannot be read, or two slicers with their own words.
- **In a public copy, a personal profile takes the name of the official one that it comes from.** The file gives both. A name that
  nothing shows to be official, and that comes from nothing, is emptied. Whole profiles that a project carries along are taken
  out, because its own settings hold everything already. The original is never touched.
- The page of a public link does not show the settings.

## Consequences

- Files that were there are read again after the update, one at a time, in the background.
- The name of a profile that someone made is now in the database and in `_slicebook.json`, where only the people of the project
  read it. The page of the file says that it contains such names.
- A name that looks official and that nothing contradicts stays in public copies. So does what a printer was named, when the
  slicer uses it as a model.
- Cleaned copies were sliced again with OrcaSlicer 2.5.4, Bambu Studio 2.9.2 and PrusaSlicer 2.7.2, from the command line: all
  the settings are there. The movements are the same with the first one and the last one. Those of Bambu Studio change from one
  run to the next, even with the same file.
- Cura writes its settings in another way, and only the height of its layers is read.

## Alternatives

- **Keeping every setting in the database**: ten times more to send with each page of a project, for something that is looked at
  now and then, and that the file holds already.
- **Translating all of them**: several hundreds, in two languages, that change with each release of each slicer.
- **Emptying every name of a profile**: simpler, but whoever gets the file no longer knows which profile to start from.
- **Leaving the names, with a warning**: whoever shares a file rarely knows what is in it.
