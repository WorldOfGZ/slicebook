# 0046 - A label is printed by the browser, and says nothing in its code

Accepted, 2026-12-26

## Context

An object leaves the workshop, and a box of parts stays on a shelf. Months later, someone holds one of them and wants another one. What it takes
is in Slicebook, but first one has to remember which project it was.

## Decision

- **The browser draws the label and prints it**, with a style sheet for the size of the paper. Nothing is installed, the server draws no
  document, and any printer that the computer knows works.
- **The code holds an address and nothing else**: `/p/`, the project, the file, then the version and its plate. Identifiers are written in 22
  characters in place of 36. The code then has 37 dots on each side for a usual address, which a phone reads on a label of 3 cm.
- **It leads to the window that prints again**, on the version that was printed. When another one is the good one since, the window says so. When the
  version is gone, it opens on the one that stands for the file.
- **It opens no door.** Whoever scans it without an account sees the page to sign in, and the address says neither a name nor a title. A label
  is not a public link: it lasts as long as the object, and nobody can take it back.
- **Words next to it**: the project, the file with its version, the filament with its weight, the height of the layers and the nozzle. They are
  enough without a phone, and without Slicebook.
- The address is the public one of the settings, or else the one of the page.

## Consequences

- A label leads nowhere once Slicebook moves to another address. Its words stay.
- Browsers add margins and headers when people let them: the window says what to choose.
- Applications of small label printers that only take pictures cannot use it.

## Alternatives

- **A PDF made by the server**: a library to follow, for what every browser does.
- **A public link in the code**: anyone who finds the object would get the files.
- **A short number kept in a table**: a shorter address, for one more thing to keep and to delete.
- **The words in the code as well**: it would be denser, and tell strangers what it is about.
