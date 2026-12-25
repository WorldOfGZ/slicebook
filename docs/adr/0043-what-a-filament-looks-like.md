# 0043 - A filament is drawn with all its colours

Accepted, 2026-12-25. Completes [ADR 0028](0028-spools-are-read.md).

## Context

A spool was drawn with one colour, the first one. A silk filament of four colours was simply pink, and nothing on the page told it
from a pink one. Others are translucent, have flecks in them, or glow in the dark.

What Spoolman says of this comes from two places:

- Each filament keeps every colour, and whether they come one after the other or run side by side.
- Nothing of its finish. It is only in the catalogue of 10,000 filaments that Spoolman fetches from SpoolmanDB, for the filaments
  that were added from there. A filament that someone typed has none.

Of the names of that catalogue that say "silk" or "matte", not one is contradicted by what is known of it. "Luminous" is
another matter: it mostly names a bright yellow.

## Decision

- **A spool has a `look`** when one colour does not say it all: its colours, how they are laid out, its finishes. It stays empty for the
  others, which are most of them.
- **The finish comes from the catalogue, and from the name.** Spoolman gives its catalogue when a spool was added from there. The words
  that brands print on their boxes, in the name or in the material, say the rest: silk, matte, translucent, transparent, clear, glow,
  marble, sparkle and glitter. It is a guess, and it only changes a drawing.
- **The catalogue is asked at most once a day**, and only what it says of finishes stays in memory. It weighs 4 MB. If it does not
  come, spools do without it, and it is asked again an hour later. Slicebook asks Spoolman, never SpoolmanDB.
- **A print keeps the look of its spools**, like their name: the spool may be gone one day. Those written down before get it from the
  spools that are still there.
- **The browser draws the turns**, as an SVG over the pictures of the spools that were made beforehand. These have no perspective, so
  each turn is the same ellipse, only moved. The script that makes the pictures says where the filament is in them.

## Consequences

- The colours and the finish are also in words on the card of a spool. A drawing is not enough for everyone.
- A name can mislead: "Satin Glow Orange" does not glow. It is corrected in Spoolman, where the name is.
- The price and the spool that Slicebook proposes for a file still follow the first colour. A sliced file only has one.
- Another manager of spools gives a `Look`, or nothing.

## Alternatives

- **One whole colour in each opening of the spool**: easy to read, but it looks like five filaments on one spool, and does not tell how the
  colours are laid out.
- **A plain spool with a dot for each colour under it**: the shelf would still show a pink spool.
- **Pictures made beforehand for each kind**: there are too many combinations.
- **Colouring the pictures point by point in the browser**: those that protect privacy blur what a page reads from a picture.
- **Asking SpoolmanDB directly**: one more address that Slicebook would talk to, for what Spoolman already has.
