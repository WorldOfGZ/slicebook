# 0039 - One print can make several objects

Accepted, 2026-12-24. Completes [ADR 0035](0035-a-complete-object.md) and [ADR 0038](0038-what-failed-on-a-plate.md).

## Context

A file said how many times one object takes it, with a whole number. That goes one way only: four prints for one lamp. Ten figures on the
same plate go the other way, and the project said that one figure cost as much as all ten.

## Decision

- **A file has a second number, `yields`**: how many complete objects one print of it makes, once unless someone says otherwise. The cost,
  the time and the weight of one object are divided by it.
- **It is one way or the other.** A file that makes several objects is taken once, and one that an object takes several times makes one.
  The server refuses both at once, and setting one puts the other back to one.
- **People say it, and Slicebook only prepares the answer.** The number of objects on the plate is filled in when someone chooses that a print makes
  several. A plate with ten objects is as often one lamp in ten parts.
- **When a part of the plate failed, the others count.** If each name is on the plate as many times as there are objects, or a multiple of it,
  an object takes its share of each name: two bases and two lids make two boxes, and one lid that failed leaves one box. If not, such as
  21 moons that all have their own name, the objects are worth each other, and only how many came out well counts.
- **An object printed again replaces the one that failed**, as before, when its file counts for nothing and has a name of that plate.
- It is written in `_slicebook.json` with the quantity, and an export brings it back.

## Consequences

- Projects that are there already do not change: every file makes one object until someone says more.
- A plate that makes two different boxes, with names of their own, counts as two halves of the same thing. They belong in two projects.
- Ten prints of a file that makes one object make ten objects. Nothing is deduced from how often a file is printed.

## Alternatives

- **A quantity of 0.1**: exact for ten, and wrong for three or for 21. Nobody thinks of a figure as a tenth of a print.
- **A fraction, or two numbers side by side**: they say everything, and also "three prints make two objects", which nobody means.
- **Deduce it from the names on the plate**: `arm` and `arm (1)` are the two arms of one figure, or the arms of two.
