# 0026 - The prices of a printer are kept with it

Accepted, 2026-12-23

## Context

Slicebook knew several printers, but the costs had one power and one wear for all of them. The wear had to be divided by
hand: the price of the printer by the hours expected from it. Printers were only those that Slicebook reads through
Moonraker, while most sliced files name one that nothing links.

## Decision

- **A printer has its own prices**: what it was bought for, its upkeep, the hours expected from it, and its power. An hour
  costs (price + upkeep) / hours, plus the electricity. The upkeep is for the whole life of the printer, like the price: it is
  one sum to share out, and nobody has to say when a nozzle was changed.
- **What is left empty is as in the settings of costs**, one field at a time. Empty is not zero: a printer that was given wears
  out for nothing, and its price is 0.
- **A printer needs no link.** `Printer.integration` may be `None`: such a printer is only there for its prices. Nothing looks
  at it, and it is not on the home page.
- **Those that sliced files name are listed by themselves**, without being saved, while costs are on. They become printers once
  someone gives them a price.
- **A printer answers to two names**: the one that people give it, and `slicer_name`, the one in files. A sliced file is looked
  for by the second one first, a print written down by the first one. Capitals and spaces do not count, and nothing is guessed
  further than that: a name that is nearly the same may be another model.
- **The integration for costs says what it wants to know of a printer** (`CostProvider.printer_type`), and gets it back in
  `Work.printer`. The form is made from it, like the one of its settings. Slicebook keeps these values without reading them.
- **A cost says whose prices it was made with** (`Cost.printer`), so that the usual power, changed without any effect on a
  file, does not look like a mistake.

## Consequences

- The prices are in the table of printers. Forgetting a printer forgets them. Switching costs off keeps them.
- They go with the integration that asked for them. Another one, with other names or limits, starts from the usual prices.
- A print keeps the cost of its day, with the name of the printer whose prices were used.
- Going back before migration 0017 deletes the printers that nothing links: there was no place for them.
- `POST /printers/hour` works out an hour before prices are saved, for administrators, and keeps nothing.

## Alternatives

- **A table of printers in the settings of costs**: everything at a glance, but a second list of printers to keep up to date,
  and too narrow on a phone.
- **One printer at a time in the settings of costs**: the same second list, behind a menu.
- **An upkeep for each hour**: closer to a journal of upkeep, which Slicebook does not have, and one more division to do by
  hand.
