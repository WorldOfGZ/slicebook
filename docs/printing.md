# Prints

All of this is optional. Slicebook manages files first: nothing about your prints is recorded unless you write it
down, and all the rest works without a printer, a spool or a price.

## Write a print down

On the page of a project, choose **Write a print down**. Only the result is asked: **Good**, **Partial** or
**Failed**, then the cause when it went wrong. The file already says the printer, the time and the weight, and
**Details** corrects them when it went otherwise. A photo and a few remarks are what helps most, months later.

With a [printer](#printers) that is linked, **Fill in from the printer** shows its last prints. Choose one: its date, its
result, the time and the filament that it took are filled in. It works days later too, for as long as the printer remembers
the print.

![The window that writes a print down: the result, a photo, remarks, and the spool with its weight already filled in](images/print.webp)

Prints appear on the page of their project. A file that was printed says so next to its details: how it went, the time and
the filament that it really took, and how far that is from what the slicer expected. With several prints, the numbers are
those of the last good one. Each plate that came out well has its date, which shows what is left to print.

Time and filament in the details of a file are always what the slicer expected. When you write a print down yourself, correct
them in **Details** if you want the difference: a [printer](#printers) that is linked does it for you.

Once there is a print, **Prints** in the menu lists all of yours, and the home page shows the last ones: choose one
to go to its line in the project.

A mistake, such as the wrong spool? **Change** corrects a print or deletes it, on the page of its project or in **Prints**.

An administrator can switch the **Print journal** off in **Settings > Server**. What was written is then hidden, and
not deleted.

## Print again

When a friend wants one too, months later, **Print again** on the page of a project holds all the answers in one window:

- which file, which version and for which printer. From an object, it goes to the sliced file that was made from it, and first to
  one that came out well
- how it went the last time, with what you wrote then
- the spool to use, the same one or one like it, and whether enough is left. If it is too light, the window says how much is missing,
  and names another spool that has enough. This needs [Spoolman](integrations.md#spoolman)
- the main settings, the time and the cost.

![The window that prints again: the object, the last print, the spool and what is left on it, the settings, the time and the cost](images/print-again.webp)

It then gives the file, or opens it in your slicer. **Write a print down** is there for afterwards, on the same file and the same plate.

## Printers

Slicebook reads what a printer is doing. It never sends it anything: no file, no start, no stop.

Klipper printers work, through Moonraker: Snapmaker U1, Voron, Sovol and others. In **Settings > Printers**, choose
**Add a printer**, then give it a name and its address on your network, with the port of Moonraker, usually 7125.

The home page then shows the printers at work, with the project when the file comes from one:

- The file is the same as one in Slicebook: it is certain.
- Only its name fits: the page says "Recognised by its name".
- Slicebook does not know it, or several projects have a file of this name: the page says that the printer "prints something
  else". **Choose its project** tells where it comes from, and the print is followed like the others. If you add the file to a
  project while it prints, it is recognised by itself within half a minute.

Only administrators see the name of a print that Slicebook does not know. It is never kept.

![The home page: a printer at work, a print to write down, projects in progress, last files and last prints](images/home.webp)

When a print of a project ends, the home page offers to write it down, already filled in with what really happened.
Without an answer, the offer goes away after 7 days. If it is not the right project, choose **Do not write down**, then
fill the print in from the printer in the right one.

## Filament

With [Spoolman](integrations.md#spoolman), you choose the spools when you write a print down. Slicebook proposes them, and says
under each one how it was found:

- **From what was in the printer.** A Snapmaker U1 knows the brand, the material and the colour of the spool in each head, from
  the chip of the spool or from what you typed on its screen. Slicebook reads this while it prints, so it has to be on.
- **From when it was last used.** Several spools fit, and Spoolman says that this one was used around that print.
- **From the colour in the file.** If your slicer keeps the colours it starts with, this one is often wrong: choose the real ones
  before you slice, or on the printer.

When there is a doubt, nothing is chosen, and the likeliest spools come first in the list. You can always choose another one.

The **Filament** page shows your spools on their shelves: their colour, what is left, what runs out and whether another one waits.
It also says which prints each one was used for.

![The Filament page: spools on their shelves, with their colour and what is left](images/filament.webp)

What is left comes from Spoolman, and Slicebook never changes it. If Spoolman does not answer, the print is written down
without its spools.

A spool that you archive or delete in Spoolman leaves the **Filament** page and the lists. The prints that used it do not
change: each one keeps the name, the colour, the weight and the price that it was written down with. If Spoolman gives the number
of a deleted spool to a new one, Slicebook tells them apart.

## Costs

With [costs](integrations.md#cost) switched on, sliced files and prints say what they cost. If you set a margin or a tax,
a sliced file also says what to sell it for. **See the details** shows every amount, and the numbers behind it.

![The window of costs: filament, electricity, wear, preparation and failed prints, then the margin, the tax and the price](images/cost.webp)

Each printer may have [its own prices](integrations.md#what-each-printer-costs). A cost that was made with them names the
printer.

From two prints on, a project says above them what they cost together, and how much of it went into those that were partial or
failed. A print that was written down without a cost, or in another currency, is not counted, and the page says so.

A print keeps the cost of its day when prices change. It does not hold a share for failed prints: those that you wrote down
already have their own cost.
