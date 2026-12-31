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

When several prints of the same file wait on the home page, **Write all down** takes them at once, each one with its own time and weight.

![The window that writes a print down: the result, a photo, remarks, and the spool with its weight already filled in](images/print.webp)

Prints appear on the page of their project. Only the last four at first: a button under them shows all of them. A file that was printed says so next to its details: how it went, the time and
the filament that it really took, and how far that is from what the slicer expected. With several prints, the numbers are
those of the last good one. Each plate that came out well has its date, which shows what is left to print.

Time and filament in the details of a file are always what the slicer expected. When you write a print down yourself, correct
them in **Details** if you want the difference: a [printer](#printers) that is linked does it for you.

Once there is a print, or something [to print](#what-to-print-next), **Prints** in the menu lists all of yours, and the home page shows the last ones: choose one
to open its project, on the file that was printed. **See the print** then goes to its line.

A mistake, such as the wrong spool? **Change** corrects a print or deletes it, on the page of its project or in **Prints**.

An administrator can switch the **Print journal** off in **Settings > Server**. What was written is then hidden, and
not deleted.

## When a part of the plate failed

One object came loose, and the others are fine: choose **Partial**. The window shows the plate from above, with a number on each object.
Touch those that failed, or tick them in the list. The page then says what was lost, in grams and in money, and only that counts as lost.

![A partial print: the plate from above, the object that failed, what it weighs and what it cost](images/partial.webp)

If you stopped an object from the screen of a [printer](#printers) that is linked, it is ticked already. The filament that it did not take is
not counted as lost.

This needs a G-code that names its objects, binary or not. Snapmaker Orca, OrcaSlicer, PrusaSlicer and Bambu Studio write them. Otherwise, as with
Cura, type the weight in **Lost filament (g)**. If you say nothing, the whole print counts as lost.

Print again what is missing, from the same file or from another one. A part is known by its name, so the object is then complete. A file that
only holds objects of a larger plate of the project counts for nothing in [a complete object](projects.md#the-parts-list), so nothing is counted
twice.

It also works from the project of your slicer, the `.3mf`: leave the rest of the plate out, slice, print, then write the print down on that file and that
plate. Slicebook takes it for the part that failed, unless the weight says that the whole plate was printed.

## From the first try to the good one

A corner lifts, you add a brim, you print again, and it holds. Months later, what did you change?

Write the prints that fail down too, and send what you slice again as a [version](projects.md#versions) of the same file. Once a print comes out well,
the card next to the details of the file says **Good in 3 tries**. It opens all of them in order, with what changed from each one to the next:

- the [print settings](projects.md#print-settings), those that Slicebook has no word for included
- what the file was made from, when you sliced another version of the object
- the printer and the spool, when both prints say which ones.

![The window of the tries: two prints that came off the plate, the good one, and the settings that changed in between](images/tries.webp)

It says what changed, and not which of these changes made the difference: nobody can tell from the files. When you printed the same version again, it says that too.

A partial print counts as a try that failed. The count starts again after each good print, and on a file with several plates, each plate has its own. Tries of
two different files are never put together, even when both were made from the same object.

## Print again

When a friend wants one too, months later, **Print again** on the page of a project holds all the answers in one window:

- which file, which version and for which printer. From an object, it goes to the sliced file that was made from it, and first to
  one that came out well
- how it went the last time, with what you wrote then
- the spool to use, the same one or one like it, and whether enough is left. If it is too light, the window says how much is missing,
  and names another spool that has enough. This needs [Spoolman](integrations.md#spoolman)
- the main settings, the time and the cost. If this filament only went well at other temperatures on this printer, the window says which
  ones: [the settings that went well](#the-settings-that-went-well).

![The window that prints again: the object, the last print, the spool and what is left on it, the settings, the time and the cost](images/print-again.webp)

It then gives the file, or opens it in your slicer. **Write a print down** is there for afterwards, on the same file and the same plate.

### A label on a box or an object

**Print a label**, in the menu of the project, makes one with a QR code. Months later, scan it with a phone: once signed in, **Print again** opens on
the version that was printed. The label also says the project, the file and its version, the filament and its weight, the height of the layers and the
nozzle, which is often enough without a phone.

![The window of a label: its QR code, the project, the file, the filament and the main settings](images/label.webp)

Choose the format of your labels: 50 x 30 mm, 62 x 29 mm, or an A4 sheet of 24 labels of 70 x 37 mm. For a sheet that is already started, **First place** says
where to begin. The last format is remembered on this computer. In the window of the browser, choose this size of paper, no margins and a scale
of 100%.

- The code leads to the [public address](proxy.md) of Slicebook, or to the one of the page without it. Open Slicebook at the address that
  your phone uses, and not at `localhost`.
- It is not a public link: whoever finds the object without an account only sees the page to sign in.
- If the address of Slicebook changes, print the labels again.

To print all that an object takes, with what is to be bought, there is [a sheet](projects.md#the-build-sheet).

## What to print next

Something to print once a printer is free? **Print later**, in the window of **Print again**, puts it on a list. Choose it twice to print it twice.
A file that is not sliced has the button on its page.

**To print**, next to **Journal** at the top of **Prints**, shows the list:

- each file with how many times it is to be printed, its time and its filament. Its project opens the window of **Print again**, with
  the settings and the button that opens the file in your slicer
- **Filament for the whole list**, against what is left on each spool. A spool may be enough for each print and not for all of them: the
  page says how much is missing, and names another spool that has enough. This needs [Spoolman](integrations.md#spoolman).

![The list of what is to be printed, and the filament that all of it takes](images/planned.webp)

A good print that you write down is taken off, whichever version of the file it was. One that failed stays. The number can be corrected at any
time, and **Take off the list** removes a line.

It is a reminder. Nothing is sent to a printer, and no filament is set aside. Everyone sees the same list, for the projects that they can open.
An older version stays as it was asked for, and the page says when another one is the good one.

## Printers

Slicebook reads what a printer is doing. It never gives it an order: no file, no start, no stop.

Printers of Bambu Lab work, without their cloud and without LAN mode. So do Klipper printers, through Moonraker: Snapmaker U1, Voron,
Sovol and others. In **Settings > Printers**, choose **Add a printer**: [Integrations](integrations.md#printers) says what each kind
needs.

The home page then shows the printers at work, with the project when the file comes from one:

- The file is the same as one in Slicebook: it is certain.
- Only the picture that the slicer drew of the plate is the same, with a Bambu Lab printer: the offer to write it down says "Recognised by
  the picture of its plate". Its name does not matter.
- Only its name fits: the offer says "Recognised by its name". Names that say nothing, such as `cube`, `part` or `test`, or that have fewer than three letters,
  are not enough.
- Slicebook does not know it, or it could come from several projects: the page says that the printer "prints something
  else". **Choose its project** tells where it comes from, and the print is followed like the others. If you add the file to a
  project while it prints, it is recognised by itself within half a minute.

Only administrators see the name of a print that Slicebook does not know. It is never kept.

![The home page: a printer at work, a print to write down, projects in progress, last files and last prints](images/home.webp)

When a print of a project ends, the home page offers to write it down, already filled in with what really happened.
Prints of the same file that went well share one line: **Write all down**, or **See them one by one**. A print where the printer stopped an
object always has a line of its own.

A Bambu Lab printer keeps no list of its prints, nor of their dates. If Slicebook was off when the last one ended, the offer says "date not
known". **Write a print down** then opens on the date, with the moment when Slicebook found it: correct it if you remember.

You never have to answer. A print that is not written down counts nowhere, and its offer goes away after 7 days. If it is not the right project, choose **Do not write down**, then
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

The list shows the colours of each spool, what is left on it and its place. **Not enough** marks those that hold less than this print
takes. When there are more than a few, type what you know of the spool: its colour, brand, material, place or number in Spoolman. "yellow
petg" finds every yellow PETG, whatever their makers call them.

![The list of spools: a search, then the most likely ones and the others, each with its colours, what is left and its place](images/spools.webp)

The **Filament** page shows your spools on their shelves: their colour, what is left, what runs out and whether another one waits.
It also says which prints each one was used for.

A filament of several colours shows all of them: rings that melt into each other when the colour changes along the filament, stripes
when the colours run side by side. Silk, translucent, sparkle, marble and glow in the dark show too. If a spool does not look
right, [correct it in Spoolman](integrations.md#colours-and-finishes).

![The Filament page: spools on their shelves, with their colour and what is left](images/filament.webp)

What is left comes from Spoolman, and Slicebook never changes it. If Spoolman does not answer, the print is written down
without its spools.

### What you used

**Statistics**, at the top of the **Filament** page, adds up what your prints used: how much, what it cost, what was lost, and
how it goes month after month. Then come your filaments and your materials, the most used first. Hover over a month, or touch it, to
read its numbers.

![The statistics: the filament used in a year, its cost and what was lost, by month, by filament and by material](images/statistics.webp)

- Only the prints that you wrote down count, with the weight that you gave.
- It works without Spoolman. The page is there from your first print, and only holds the statistics. No spool is written down with
  a print, but it keeps the material and the colour of its file: **PLA**, **White**. Colours that look alike share a line.
- All the filament of a failed print is lost. Of a partial one, it is what the
  [objects that failed](#when-a-part-of-the-plate-failed) weigh, or all of it if you said nothing.
- The cost is the one of the filament alone, without electricity nor wear. It needs [costs](integrations.md#cost).
- Once your prints go back further than 12 months, you can choose a year, or look at everything since the beginning.
- Each person sees the prints of their projects. An administrator sees all of them.

The card of a spool says the same of this spool, and how long what is left lasts if you go on at this pace.

### The settings that went well

The card of a spool lists the temperatures that its filament printed well with: the nozzle, the bed and its surface, on which printer, how many good prints had
them, and the last one. The most used come first.

- Nothing has to be typed. The settings come from the files of the prints that you wrote down as **Good**, and need a file that says them, from
  OrcaSlicer, Bambu Studio, PrusaSlicer, Cura or their relatives. A G-code of Cura for two extruders may not say enough: write the print down on
  its project.
- They are those of the filament and not of the spool: the next spool of the same one, with the same name in Spoolman, has them from the start.
- With several filaments of the same material in one file, nothing says which one was used where: this print is left out.
- They come from the file. What someone changes on the screen of a printer is not known.

### When a spool is gone

A spool that you archive or delete in Spoolman leaves the **Filament** page and the lists. The prints that used it do not
change: each one keeps the name, the colour, the weight and the price that it was written down with. If Spoolman gives the number
of a deleted spool to a new one, Slicebook tells them apart.

## Costs

With [costs](integrations.md#cost) switched on, sliced files and prints say what they cost. If you set a margin or a tax,
a sliced file also says what to sell it for. **See the details** shows every amount, and the numbers behind it. The cost of a print
opens the same window when you click on it, and so does the one of a file in the [parts list](projects.md#the-parts-list).

A small print that looks expensive is often mostly **Preparation**: that time counts once for each print, whatever it weighs.

![The window of costs: filament, electricity, wear, preparation and failed prints, then the margin, the tax and the price](images/cost.webp)

Each printer may have [its own prices](integrations.md#what-each-printer-costs). A cost that was made with them names the
printer.

From two prints on, a project shows two amounts above them:

- **One object comes to** is what you spent for the complete objects, divided by how many there are. What failed on the way is in it.
  Good parts that still wait for the others are not, and neither are the supplies. It follows how many times
  [an object takes each file](projects.md#the-parts-list).
- **Spent in all** is the sum of all the prints. **See the details** tells how much of it was filament, electricity, wear and preparation.

While no object is complete, the page names the parts that are missing. **See what it takes** leads to the [parts list](projects.md#the-parts-list):
a file that is not a part of the object, such as a test, can be taken out there.

![The prints of a project: what one object comes to, what was spent in all, and what was lost](images/spent.webp)

The bar then tells what went into objects that came out well from what was lost: prints that failed, and the objects that failed on the
others. A print without a cost, or in another currency, is not in these amounts, and the page says so. Its parts still count for the
complete objects.

Prints that were written down before you switched costs on have none. **Work out the cost with the prices of today** gives them one, from their
time and their weight. Those that already have a cost keep it.

A print keeps the cost of its day when prices change. Correcting it works its cost out again. It does not hold a share for failed prints: those that you wrote down
already have their own cost.
