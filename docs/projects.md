# Projects

A project holds the files of an object, all their versions, your notes and your photos.

## Find a project

![Eight projects, their objects drawn at the same scale](images/library.webp)

**Projects** lists those that you can see, without the archived ones until you ask for them. Objects are drawn at the same scale, so that a clip looks smaller than a
lamp: **Fitted** makes them all as large as their frame.

A project is an idea, in progress, done or archived. Change it under its title, on its own page.

Under the title of **Projects**, three lists limit the projects to a status or a tag, and put them in order: the last changed first, the last created,
from A to Z, or the largest first, which says what [each one takes](#what-a-project-takes). The order is remembered by your browser. The tag is in the address of the page: keep it as a bookmark.

The first object stands for its project. When it says little, open the menu of the project, then **Choose its picture**:
any object, plate or photo will do. An object that is chosen also opens first on the page of the project and on its
public links. An object that nobody opened yet has no picture: it is drawn once you choose it.

### Draw the missing pictures

After an import, many files have no picture yet, because nobody opened them. **Draw the missing pictures**, in the menu next to the
title of **Projects**, says how many and makes them all, one after the other. It is only there when some are missing. Stay on the
page while it works. **Stop** keeps those that are done.

- A file that cannot be drawn is named, with a link to its project. It may be damaged. Your browser does not try it again by
  itself.
- A phone leaves files of more than 60 MB to a computer.
- Whoever only views projects has nothing to draw.

### Small pictures

A 3MF from a site of models often brings its cover and photos of the finished object. They are proposed there too, under
the name of the file. The one you choose joins the photos of the project.

Small pictures are all of the same shape, so a photo that stands upright, or a very wide one, is cut. Open it, and
slide the frame over what you want to show. It opens by itself when you choose such a photo for the project. Lists, the search
and public links follow. **Centre** goes back to the middle.

### Author and licence

For a model that you did not draw yourself, open the menu of the project, then **Change the project**, and **Author and licence**: who designed
it, its licence, and the page that it comes from. They are shown under the description, and the name leads to the text of the licence when it
is a known one.

A 3MF often says who designed it. The window then shows what each file says, and **Use it** copies it. Nothing is filled in by itself, and what the
files say is not kept.

[Public links](sharing.md#author-and-licence) show them too.

The search bar, at the top of every page, looks in titles, tags, authors, files, supplies, comments, notes and links. All the words
must be there, in any order, with or without accents: `lamp arm` finds the arm of the lamp.

## Files

**Add files**, or drop them anywhere on the page.

| Kind | Formats | What Slicebook does with them |
| --- | --- | --- |
| Mesh | STL, OBJ, 3MF | Shows them in three dimensions, measures them, compares their versions, finds the photos in a 3MF |
| Sliced file | G-code, binary G-code, sliced 3MF | Reads the time, the weight, the filaments, the plates and the [settings](#print-settings) |
| Source | SolidWorks, FreeCAD | Shows the preview they hold, and what they say: program, material, mass, variants |
| | STEP, Fusion, Blender... | Keeps them |
| Other | Anything else | Keeps them |

Closing the window while files are on their way stops them, after a question. Those that have fully arrived stay.

A file is refused when its content does not match its extension: it is often one that was cut short. The largest
size accepted, 500 MB, can be changed in **Settings > Server**.

**You already have it:** says that the very same content is in one of your projects, and where. Take it out of the list, or choose
**Add anyway**.

Each plate shows its filaments, by their material and their colour. The 3MF of Bambu Studio, OrcaSlicer and Snapmaker Orca
tell them before slicing too, painted ones included. The project of [Cura](#files-of-cura) tells them as well.
What each one weighs is only known once the plate is sliced.
Its picture is the one that the slicer left in the file. Without it, a plate that is alone in its file shows the object, and the others stay empty.

![A G-code: the print that came of it, its time, its weight, its cost, its settings, and the version that it was made from](images/sliced-file.webp)

An object stands on its side? Some CAD programs, such as SolidWorks, have another idea of what is up. **Lay it down** turns
it by a quarter, and **Another side** tries the others, for everyone who looks at this version. **As in the file** comes
back. The next version starts the same way. The file itself does not change: lay the object down in your slicer as well,
or give SolidWorks an output coordinate system whose Z goes up, in the options of the export.

An export can be tied to the CAD file that it comes from: **Say which**, on the line **Made from**. You then know which one
to open to change the object. Slicebook cannot turn a SolidWorks file around nor convert it: only SolidWorks can.

### Files without a project

You do not have to know where a file goes to keep it. On the home page, **Add files**, or drop them anywhere: they
wait under **To sort**.

![The files to sort on the home page: a new version of a file, a new project, and one that is there already](images/to-sort.webp)

- Slicebook proposes a place from the name: `arm_v4.stl` becomes a version of `arm.stl`, and a name that it does not know
  starts a project. Correct it in the list if needed, then **Sort**, or **Sort all**. Nothing is sorted by itself.
- When a name leads to several places, the list says **Choose where it goes**. It says so too when the project was made by someone
  else, because the people of that project will read the file.
- **You already have it:** says where the very same file is. Take the copy away.
- Nobody else sees them, administrators included. They wait as long as you like.

On Android, the installed application is in the menu that shares a file: see
[Share files from a phone](#share-files-from-a-phone).

### Roles and names

Next to the number of files, a small list limits them to one role: the sources, for example, or the sliced files. It is
there as soon as a project has two roles.

The three dots next to a file rename it, correct its role, or delete it. **Colour** is the one of the filament that
the object is meant for.

### Print settings

A sliced file, or the project of a slicer, shows the height of its layers, its walls, its infill and its supports. **See all the
settings** opens the others: the profile, the order of the objects, the seam, the brim, the gap to the supports, the temperatures, the
speeds and the filaments.

![The settings of a print: its profile, and what was changed in it](images/print-settings.webp)

- **changed** marks what departs from the official profile. This is what to set again in the slicer. PrusaSlicer does not say
  it, so nothing is marked in its files.
- A changed setting that Slicebook has no word for is listed under **Other settings that were changed**, with the name that the
  slicer gives it.
- When some objects have settings of their own, or a part of their height has, the page says how many, and the window which ones. Supports
  that only some objects have show as **Yes**, with their number.

What you do by hand on an object is there too, and each version is compared with the one before:

- **Supports added by hand** and **Supports kept away** name the objects where you painted them, or placed a volume that asks for them or
  refuses them. Most slicers print none of them while supports are turned off, and the window says so. Cura prints those that you painted.
- **Painted seam**, **Painted fuzzy skin** and **Variable layers** name their objects. **done in another way**, between two versions, means that
  the same objects were painted again.
- **During the print** gives the height of each pause, change of colour, change of filament and added G-code. **Print again** reminds you of
  the first three.

Once a file is sliced, **none printed** next to the supports means that they are turned on and that the plate has none: nothing hangs, or
they wait for a place that you did not give.

A G-code alone says less than a project: neither what you painted, nor the variable layers, and only the pauses and the changes that the
slicer writes in it. Send the project, or the `.gcode.3mf` of OrcaSlicer and Bambu Studio, to have all of it. Slicebook then says nothing of
what it does not know. In a `.bgcode`, pauses and printed supports are not read.

They are read in the files of OrcaSlicer, Bambu Studio, Snapmaker Orca, PrusaSlicer, [Cura](#files-of-cura) and the slicers made from
them. A 3MF that you save in PrusaSlicer or in Cura has them too, before it is sliced.

### Files of Cura

Cura does not write the same things in each of its files. Send the G-code to know how long a print takes, and the project to know how it was
set.

| | G-code | Project (`.3mf`) | `.ufp` |
| --- | --- | --- | --- |
| Settings | Only those that were changed from the profile | All | All |
| Time and number of layers | Yes | No | Yes |
| Weight | Only with the script "Display Info on LCD" of Cura | No | Yes |
| Material of the filament | Only with the script "Display Info on LCD" of Cura | Yes, with its colour | Yes |
| Picture of the plate | When Cura put one in it | Yes | Yes |
| Settings of one object, supports kept away | No | Yes | No |
| [Weight of each object](printing.md#when-a-part-of-the-plate-failed), for a print that failed in part | No | No | No |
| Pauses and changes of colour | Yes | Yes, without a raft nor adaptive layers | Yes |

- In a G-code, a setting that nobody changed is not written anywhere. Slicebook shows **-**, or leaves its line out, and guesses nothing. When supports are
  printed, it says **Yes**, without their kind.
- Between two versions of a G-code, **as the profile** stands for what one of them did not change.
- What you paint in Cura is only in its project: supports, the seam, and the filaments, which show with those of the plate. Cura prints the supports that you
  painted even when supports are turned off, so they count as **Yes**.
- The angle of the supports is the one that the slicer shows. Cura counts it from the vertical, and the others from the bed.

## The parts list

A lamp takes four times one plate, once another, and eight screws. **Parts list**, between the photos and the links of a project, adds
up what one complete object takes. **See what it takes**, under the cost of a sliced file, leads to it.

![A complete object: how many times each file is printed, the supplies, and what all of it costs](images/complete.webp)

**Change**, on the line of a file, asks what this file is to one object. **Change the file**, in the menu of a file, asks it too.

![What a file is to one complete object, in four answers](images/complete-part.webp)

- **It takes one print**, unless you say otherwise. A plate that already holds the four pieces of a lamp is one print.
- **It takes several prints**: four times the plate of a foot, for a lamp with four feet.
- **One print makes several**: ten figures on the same plate. Each one takes a tenth of its time, its filament and its cost. When two
  of them fail, the project counts eight.
- **It is not a part of it**: a test, a jig, or the same plate sliced for another printer. Its line stays, so that you can count it
  again. A file that only holds objects of a larger plate, to print one of them again, starts here.

The same plate sliced for two printers counts once: the first file stays, and the other one starts as **It is not a part of it**. Prints of both
make objects. Slicebook recognises them by the names of their objects and of their printer, when their G-code has them. Otherwise, say it on
one of the two. The files that were there before this rule are left as they are.

Printing the same file ten times changes nothing to it: that makes ten objects, and Slicebook never takes it for one that needs ten
prints.

- **Add supplies** takes what is not printed: screws, magnets, a bulb. Press **+** on each item as many times as an object needs it, or type the
  number, then **Add to the project**. What you look for and is not there can be described right away. **Change**, on a drawer, corrects an item
  that is there, and **Manage supplies** leads to [all of them](#supplies).
- **Change**, on the line of an item, says how many an object takes. **Change the item**, in the same window, changes its name or its price for
  [every project](#supplies).
- With [Cost](integrations.md#cost) switched on, the total says what an object costs and what it sells for. An item without a price says so on
  its line, and is not counted.

Only sliced files have a time, a weight and a cost. Public links show neither quantities nor supplies.

## The build sheet

You make two lamps: how many plates are left, and which screws do you need? **Build sheet**, at the top of the **Parts list**, lists it with boxes to
tick.

![The sheet of a project: the prints with their boxes, what is left, and what is to be bought](images/sheet.webp)

Say how many objects you make with **-** and **+**, up to 99, and the numbers follow.

**To print** has one box for each print.

- A good print that you write down in the [journal](printing.md#write-a-print-down) ticks its box by itself. If you ticked it before, it counts once.
- The time, the weight and the filament are those of the last print that came out well, or else those of the file.
- A file that is not sliced yet is there too, until you add the sliced file. When it should not be, choose **It is not a part of it** in the
  [parts list](#the-parts-list).
- Beyond 24 prints of the same plate, a number with **-** and **+** takes the place of the boxes.

**To buy** has one box for each item. Tick what you have. The price at the top is for the rest.

- If you make more objects, a box is empty again as soon as you do not have enough: the line then says how many you have and how many are missing.
- With [Spoolman](integrations.md#spoolman), a filament is there too when no spool has enough of it for what is left to print.
- It is not a stock: what you tick here changes nothing in the other projects.

Everyone who can change the project ticks the same sheet, from any device. Slicebook does not keep who ticked what. **Untick everything** starts again for other
objects: the prints of the journal stay there, and do not count for the sheet any more.

### On paper

**Print the sheet** makes a version to take to the printer or to the shop, with what is ticked already. On a phone, it is behind the three dots.

![The sheet on paper: a picture of each print, the supplies at their real size, a ruler and a QR code](images/sheet-paper.webp)

- Screws, nuts, washers, inserts, standoffs, magnets, springs and rods whose name gives a size are drawn at their real size: lay a screw on the
  paper to know which one it is. In the window of the browser, choose no margins and a scale of 100%. The ruler has to measure 5 cm.
- The QR code opens the sheet in Slicebook, once signed in, at the same address as [labels](printing.md#a-label-on-a-box-or-an-object). At `localhost`, there is
  none.

## Supplies

What you buy ready made is described once, and serves in every project. **Supplies**, at the top of **Projects**, shows all of it as drawers, one row
for each category. **Manage supplies**, in the window that adds them to a project, leads there too.

![Supplies in their drawers, and the card of a screw with its price and its projects](images/supplies.webp)

Open a drawer to see what an item costs, where it is bought and which projects take it. **Change** corrects it, and **New item** describes another one:

![A new item: a drawing for each kind, then its size, which makes its name](images/supply-new.webp)

- **What is it?**: touch the drawing that looks like it. Your categories are there, and the usual ones that you do not have yet, such as **Screws**,
  **Standoffs** or **Magnets**. **Other, or a category of your own**, under them, is for all the rest: write the category in your own words, or leave it
  empty. A new one gets a drawing from its name, and you can choose another among thirteen. It is then a drawing to touch like the others.
- **Size** and **Detail**: `M2.5 x 8` and `countersunk` are enough, and make the name. The usual sizes are proposed as you type, without those that you
  have already, and any other one does too. **Change**, next to the name, lets you write it as you like. What has no size, such as electronics, only asks
  for its **Name**. The drawing follows the size, and a name is there once, whatever its capitals, its accents and its spaces.
- **Price paid** and **For how many**: 6 for a box of 100, and Slicebook works out the price of one. They are there once
  [Cost](integrations.md#cost) is switched on.
- **Where to buy it again**: the **Reference** that the shop gives it, and a **Link**. Both are optional. Slicebook never opens the link by itself.

If you have another word for something, rename its category with **Change**, next to it. You then write the whole name of one item, and the next ones
take your word from it. That is also where its drawing changes. A category goes away with its last item.

A new price counts at once in every project that takes the item. Prints that were written down do not change.

An item that a project takes cannot be deleted: remove it from the project first. There is no stock to keep.

Everyone who has an account sees the supplies and their prices, and those who can only view cannot change them. An item names the projects that you
see. Of the others, it only says how many there are.

## Versions

**Add a version** never replaces anything. Each one has its number, its date and its comment, and all of them stay
in the band below the object. Its name can be anything: Slicebook proposes the file that it belongs to, and keeps the
name it was sent with.

- **The good version** is the one to share and to print. It is the last one, until you tick this box on another: a new version can
  then be a mere try. A check mark shows it in the band. It opens first, and it is the one that a public link and the list of
  projects show. When a print comes out well with another version, the window that writes it down proposes to tick the box
  for you. Untick it to go back to the last one.
- **Restore this version** brings an old one back. It becomes a new version, and nothing is lost.
- **Compared with v1** shows on the object what was added, in red, and what was removed, as a red ghost. The volume,
  the size, the time and the weight are compared next to it. When only the colours changed, it says so and shows them.
  From three versions on, the arrow at the end of this button opens the other ones: pick any older version.

  ![A comparison: what was added is red, what was removed is a red ghost](images/comparison.webp)

  For a sliced file, **Settings that change** only lists what is not the same: change the infill, and you only see the infill. All
  the settings of both files are compared, hundreds of them, before it says that **All the others are the same.** Those that
  Slicebook has no word for are folded, with the name that the slicer gives them. Files of two different slicers have different
  words: only the main settings are compared then.

- A sliced file can say which versions are on its plates: **Say which**, on the line **Made from**. You then know what
  a G-code holds, long after.

## Open in a slicer

From a computer, the yellow button opens the file in your slicer. The first time, say which ones are installed: a
browser cannot tell.

Snapmaker Orca, OrcaSlicer, Bambu Studio, Cura, ElegooSlicer and QIDI Studio can be opened this way. PrusaSlicer
only accepts two sites, Printables and Thingiverse: use **Download**, in the arrow next to the button.

The slicer gets an address that works for 5 minutes, for that file only.

## Send from a slicer

Some slicers can send here what they have just sliced, without a file to export and to find again. They do it as they would send it to a
printer that runs OctoPrint.

| Slicer | Can it send? |
| --- | --- |
| OrcaSlicer | Yes. For a Bambu Lab printer, first tick **Use 3rd-party print host** in the settings of the printer, with the advanced ones shown |
| PrusaSlicer | Yes |
| Bambu Studio | Only with the profile of a printer that is not a Bambu Lab |
| Snapmaker Orca | As OrcaSlicer, but never with the profile of the U1: its files only go to the printer. Export them, then add them to their project |

On the computer that has the slicer, open **Settings > Account > My slicers**, then **Set up sending**. Choose your slicer: the window gives the
address, makes the key, and says each step with the words of that slicer. It is done once.

One step matters more than the others in OrcaSlicer and those made from it: give the printer **another name** at the top of the window, "Slicebook"
for example. It makes a copy. With the same name, your printer would lose the address that it has now.

From then on, choose the "Slicebook" printer, slice, then send with **Upload**.

The file waits on the home page, under **To sort**, with its project proposed when its name leads to one.

To leave out the sorting, make the key yourself in **Settings > API tokens**, with the rights **Send files from a slicer**, and let it reach a
single project. The file becomes the next version of the one that has the same name, or a new file. What OrcaSlicer adds to names, such as `_PLA_1h7m`, does not count. The very same file sent twice is added once.

**Upload and Print** is refused: Slicebook never starts a print. The key only sends files. It reads nothing, so whoever finds it in the settings of
your slicer learns nothing of your projects.

## Notes, photos and links

- **Notes** are written in Markdown, with buttons for those who do not know it. What they become shows next to the text,
  or behind **Preview** on a small screen. They are also files of your [library](library.md). What a note said before each change is
  kept: **Old versions**, in its menu, shows them, brings one back, or empties the history for good. Only those who can change the
  note see them.
- **Photos** are drawn again by your browser before they leave it: the position, the date and the model of your phone
  stay on the device.
- **Links** keep the page a model comes from. Slicebook never visits them.

## On a phone

The same pages, with the menu at the bottom. A tap on the object gives it the whole screen.

<p>
  <img src="images/phone-home.webp" width="260" alt="The home page on a phone">
  <img src="images/phone-library.webp" width="260" alt="The projects on a phone">
  <img src="images/phone-project.webp" width="260" alt="A project on a phone">
</p>

### Install it as an application

Slicebook then has its own icon, and opens without the bars of the browser. On a computer too, in a window of its own.

Browsers ask for an address in `https://`: [Proxy and HTTPS](proxy.md) says how to have one. Then, in **Settings**, under
**Display**, the line **Application** has the button, or says where the browser hides it:

| With | Where |
| --- | --- |
| Chrome or Edge | **Install** |
| An iPhone or an iPad | The Share menu of the browser, then Add to Home Screen. You sign in there once more |
| Firefox on Android | The menu of the browser, then Add to Home screen |

No icon on an iPhone? A sign-in in front of Slicebook may hide it: [Your own sign-in in front](proxy.md#your-own-sign-in-in-front)
says which path to leave out of it.

### Share files from a phone

Once Slicebook is installed with Chrome on Android, it is among the applications that a file can be shared with. The file then
waits under **To sort**, on the home page.

- Several files at once are fine. Photos are not taken here: add them on the page of their project.
- An application that shares a link instead of the file, as sites of models often do, cannot be taken: download the file, then
  share it from **Files**.
- An iPhone does not offer this to web applications. Use **Add files** on the home page, which opens your files.

### When Slicebook cannot be reached

Away from home, or while the server restarts, the page says **Offline**, and comes back by itself. It shows nothing from
before, because it may have changed since. What you were typing in an open window is still there when it is back.

<img src="images/phone-offline.webp" width="260" alt="An empty plate and the word Offline, with a button to try again">

Over plain HTTP, this works for a page that is already open. Otherwise the browser shows its own error.

## Work with others

**People**, in the menu of the project, gives access to someone who has an [account](accounts.md). It is only there once
you have invited someone:

| Role | May |
| --- | --- |
| **Viewer** | Look, download |
| **Editor** | Also change files, notes, photos, links and prints |
| **Owner** | Also share, choose people, delete the project |

Nobody else sees the project, except administrators. [Who may do what](reference.md#who-may-do-what) has the whole list, with what the role of an account
adds or takes away.

## The trash

What you delete goes to the trash for 30 days, then is erased from the disk. **Trash**, in the menu next to the title
of the list and of each project, brings it back or erases it at once. **Settings > Server** changes the duration.

- A project comes back with its files, versions, notes, photos, links, supplies, prints and people. Its [public links](sharing.md) do not: create new ones.
- What was deleted from a project that is in the trash itself comes back after that project.
- When the name was taken in the meantime, what comes back gets another one, such as `lamp-2`.

Files in the trash still take room on the disk.

## What a project takes

The size of the whole project is next to the number of its files. Click on it to see what it is made of:

| Line | What it counts |
| --- | --- |
| **3D files** | The version shown of each file: sources, meshes and sliced files |
| **Documents and others** | The same for the files whose role is **Other**: a manual in PDF, a drawing, a table |
| **Other versions** | All the versions that are not the one shown. Often the most |
| **Photos**, **Notes** | Those of the project |
| **Pictures made by Slicebook** | Drawings, small and light copies, in `data`. They are not in your library |

What is in the trash is not counted there. To find where there is room to gain, put the projects in order with **Largest first**.

An administrator sees the whole in **Settings > Server**: what Slicebook takes in `data` and in the library, trash included, and
what is left on their disks. A warning shows when less than a tenth of a disk is left, or less than 5 GB on a large one.
