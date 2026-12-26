# 0035 - A complete object is counted from its files

Accepted, 2026-12-24. Completes [ADR 0025](0025-cost-and-sale.md).
Completed by [ADR 0038](0038-what-failed-on-a-plate.md), [ADR 0039](0039-several-objects-at-once.md), [ADR 0041](0041-one-plate-for-two-printers.md) and [ADR 0048](0048-one-list-of-supplies.md).

## Context

The cost was the one of a plate. A lamp takes four times one of them, once another, eight screws and a bulb. What the lamp
costs was worked out by hand, on a paper that nobody found again when the price of the filament changed.

## Decision

- **Each file says how many times an object takes it**, once unless someone says otherwise. Zero leaves it out: a test, a jig, the
  same plate sliced for another printer.
- **It counts the file, not the pieces on it.** A plate that already holds the four pieces counts once. Slicebook knows the names
  of what is on a plate, and does not guess which pieces an object needs.
- **Only sliced files have a time, a weight and a cost.** The quantity of a mesh is shown next to it, for whoever slices it. The version
  that stands for the file counts ([ADR 0032](0032-the-good-version.md)).
- **What is not printed is a list**: a name, a quantity and, if someone knows it, the price of one. It belongs to its project. *Superseded*
  by [ADR 0048](0048-one-list-of-supplies.md): the project keeps the quantity, and the rest is said once for all of them.
- **There is no stock.** A name typed in a project is proposed in the others, with its last price. Changing one changes no other
  project, and nothing is counted down. *Superseded* by [ADR 0048](0048-one-list-of-supplies.md), except that there is still no stock.
- **The total adds what is known, and says what is not.** An article without a price says so on its line, and a file that someone left
  out keeps its own. Nothing passes for free without a word.
- The cost and the sale follow the rules of a print, for all of it at once: the integration gets the work and what the hardware
  costs (`Work.hardware`), and answers with one selling price.
- Quantities and hardware are written in `_slicebook.json`, so an export brings them back. A public link shows neither.

## Consequences

- Two files that hold the same plate, for two printers, both count at first: one of them has to be put to zero. *Superseded* by
  [ADR 0041](0041-one-plate-for-two-printers.md) when their objects have names.
- The hardware of a print that was written down is not in its cost: a print is a plate, and not an object.
- Without the Cost integration, the page still adds times and weights. There is no amount, because nothing says in which currency.

## Alternatives

- **Count the pieces on the plates**: names such as `arm.stl` and `arm (1).stl` do not say what an object needs, and a wrong total looks
  as sure as a right one.
- **A catalogue of parts with its stock**: a second application inside of this one, wrong as soon as someone takes a screw.
- **A project inside of a project**: closer to CAD, and a lot to understand for four screws.
