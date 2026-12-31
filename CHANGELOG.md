# Changelog

New entries go under `[Unreleased]`, one or two lines each. Versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Features

- None.

### Fixes

- None.

### Breaking changes

- None.

## 0.7.0 (2026-12-31)

### Features

- **The files of Cura say how they were sliced.** Its projects and its `.ufp` give every setting, its G-code what was changed from the profile, and all of them
  the pauses. A `.ufp` also gives its weight and the picture of its plate. What you paint in Cura shows too. The files that are there are read again
  after the update.
- **What you do by hand on an object** shows with the settings of a print, and between two versions: supports painted or kept away, the seam, the
  fuzzy skin, variable layers, and settings for a part of the height. Slicebook says when painted supports are not printed, because they are turned off.
- Pauses, changes of colour or filament and added G-code show with their height, and **Print again** reminds you of them.
- **See all the settings** also gives the order of the objects, the scarf joint, the wall generator, the gap to the supports and the corrected sizes.
  It says when supports are turned on and none is printed. The files that are there are read again after the update.
- **Settings > Backup** lists the files that say less since they were read again: a picture, a weight or supports that an update lost. Until now,
  nobody knew.
- **A `.bgcode` says as much as a `.gcode`**: its pauses and changes of colour, the supports that are really printed, and the weight of each object.
  Until now, only its settings were read. The files that are there are read again after the update.
- **What did you change since the print that failed?** Next to a file that came out well after other tries, **Good in 3 tries** opens all of them in order,
  with the settings, the printer and the spool that changed from one to the next.
- **Settings > Backup** gives you the last copy of the database in your browser. Your password is asked again, and the activity log says who took it.
- The objects of a G-code that PrusaSlicer makes for the printers of Prusa have their weight, for a print that failed in part.

### Fixes

- PrusaSlicer writes the notes of a print twice in a G-code, and public links gave the second ones to the visitors. They are removed, and so is the name of a
  personal profile that the printer would show on its screen.
- With PrusaSlicer and a Klipper printer, the names of the objects were in quotes, and what you stopped on the printer was not ticked.
- A 3MF without a picture of its plate, as scripts and some programs write them, shows its object there. The plate looked empty.
- In a G-code of Cura, the script "Display Info on LCD" writes the names that you gave to your profile and to your printer. Public links gave them to the
  visitors. They are removed. That script also made one filament count for two.
- The time of a G-code that Cura makes for an UltiMaker printer was not read.
- In a project of Cura, a block that keeps supports away was drawn with the object.
- A project of Cura downloaded from a public link lost what was painted on its objects: the supports that you had painted were not printed.
- Supports that are only on some objects of a file show as **Yes**, with their number, and as a change between two versions. The page said **No**.
- The command `backup` wrote a line of the logs before the path of the copy, and a script took both.
- After an import that deletes its originals, the page could go on showing a folder that was gone, or files as missing from it.

### Breaking changes

- None.

## 0.6.0 (2026-12-30)

### Features

- None.

### Fixes

- A security audit read the whole of Slicebook, and what follows comes from it. Most of it needed an account, a public link or a printer that lies.
  Update when you can.
- A very long name, in a file, a note or an answer of a printer, could keep the server busy for minutes. It is read at once, or refused.
- Someone who is sent away, loses a role or whose link is stopped could still finish what they had begun, for as long as a file was being sent. Their
  rights are read again at the end.
- A new password, and two-step sign-in when it is turned on, also end a copy of your own session. A new password withdraws the links to choose one.
- The copies of the database hold no session any more. After an older one is put back, everyone signs in again.
- Files given by a public link lose more of what is personal: notes of the slicer, whole personal profiles, folders of a computer in the 3MF of Cura, and
  what a program wrote after the last triangle of an STL. A file that cannot be cleaned is not given.
- The files and the photos of a link with a password have a key each in their address, and not the one that opens the whole page. Visitors do not
  see when a file was added either.
- Behind some proxies, a visitor could choose the address that the server counts attempts for. An address with a port, or on a second line, is
  now read as it should be.
- A weight, a date or a quantity out of all proportion made the statistics or the list of projects fail for everyone. It is refused.
- A 3D file made to freeze the browser is refused by the viewer, and an object that closed the page is not drawn by itself at the next visit.
- A printer or a Spoolman that answers without an end, very slowly or with nonsense is shown as away, and does not hold the others up.
- Cleaned copies, pictures and files that wait leave 100 MB free on the disk, like all the others.
- Putting an older database back no longer takes the folder of another project, nor a photo that only looks like the right one.
- An imported folder with long lists, repeated files or a damaged history comes in seconds, and is told apart from an export that is whole.
- A token limited to one project learns nothing of the others, and does not change the price of a shared item. The project of someone else is no
  longer chosen in advance for a file **To sort**.
- Another site could put files in **To sort** through the installed application. They now only go to the page that they were shared with.
- The forms to report a problem say to remove the setup code from the logs, and the robot that answers first only links to pages of the project.
- The image is built from parts that are named by their fingerprint, and from no package that would have to be compiled.

### Breaking changes

- In the API, `folder` of a project is `null` unless the caller is an administrator, and the key of a public link with a password goes in the header
  `X-Share-Key`. Dates of prints go from 1984 to 2100.

## 0.5.0 (2026-12-27)

### Features

- Screws, inserts, magnets and all that is bought ready made are described once for every project, with a price, a reference, a link and a category.
  **Supplies**, at the top of **Projects**, shows them in drawers, each with a drawing that follows its size. The categories are yours.
- A new item starts with a drawing to touch, such as a screw, a standoff or a magnet. Its size makes its name, and the usual sizes are proposed,
  M2.5 included.
- **Add supplies**, in the **Parts list** of a project, takes several of them in one go. **Change**, on a drawer, corrects one without
  leaving the project. A price that changes counts in every project at once.
- **Build sheet**, at the top of the **Parts list**, says what is left to print and to buy for as many objects as you make, with boxes to tick. Good prints
  of the journal tick theirs by themselves. It also goes on paper, with screws and inserts at their real size and a QR code that leads back to it.
- The documentation has short answers to common questions, every message with what to do, and every setting, limit and format in one page.
- The README and the film on slicebook.eu tell a whole project, from its files to the day you make it again. In the examples, the camera mount has the
  holes of its inserts, and its ball joint is sliced too.

### Fixes

- An imported folder with more than 5000 files says how many are left out, before you start and once it is done. They were left without a word.

### Breaking changes

- The hardware that you typed in your projects becomes that list. The same name in several projects is now one item, with the last price that
  someone typed: the cost of some projects may change.
- Everyone who has an account sees the names and the prices of that list, also of what was typed in a project that they do not see. They never
  learn which project it is. Read the list after the update if a name says too much.
- For scripts, `/projects/{project_id}/hardware` still takes a name and a price, and the price is now the one of every project. `PUT` on a line takes
  another item instead of renaming it: use `/articles` for that.

## 0.4.0 (2026-12-26)

### Features

- Spools show their colours in the list when you write a print down, with what is left and where they are. From seven choices on,
  a search finds one by its colour, brand, material or place.
- The page of a project says what it takes on the disks, documents, photos and older versions included: click on the size to see what it
  is made of. **Largest first** puts the list of projects in that order.
- **Settings > Server** says what Slicebook takes in `/data` and in the library, what is left on their disks, and warns when one is nearly
  full. The library is not gone through for that, however slow a NAS is: only the size of the photos that are there already is read,
  once, in the background, after the update.
- A project can say who designed its model, its licence and the page that it comes from. Public links show them, since many licences ask to name
  the author and the files that are shared do not name anyone. A 3MF that says it proposes them, and nothing is filled in by itself.
- OrcaSlicer, PrusaSlicer and some others can send a sliced file straight to Slicebook. It waits on the home page with its project proposed,
  or goes in by itself with a token limited to one project. **Set up sending**, in **My slicers**, gives the address, the key and the steps of each
  slicer. The key only sends files, and asking for a print is refused.
- **Print later**, in the window that prints again, puts a file on a list of what is to be printed. **To print**, next to the journal in
  **Prints**, says what the whole list takes in time and in filament, and which spool will not be enough. Each good print that you write
  down is taken off. Nothing is sent to a printer.
- The card of a spool says which temperatures its filament printed well with, on which printer and how many times. **Print again** reminds you of
  them when the file asks for something else. It comes from the prints that you wrote down: there is nothing more to type.
- **Print a label**, in the menu of a project, makes a label with a QR code for a box or an object: its code opens all it takes to print it again,
  and its words say the main things without a phone. In 50 x 30 mm, 62 x 29 mm, or on an A4 sheet.
- **Settings > Server** allows public links for the whole instance, or stops them all at once. **Who to contact** is shown on public pages, on
  invitations and in every account, when you fill it in.
- **Settings > About** has the version, the source code, the licence, where to write about a problem, and how to support the project.
- **Your data** now holds everything that you made: projects, versions, notes, photos, prints, and what is in the trash. An administrator can download
  it for someone whose account is disabled, from **Manage** in **Settings > People**.

### Fixes

- A project exported by a newer Slicebook is no longer imported with a part of it lost: the page says to update this one first,
  and its folder stays as it is.
- A photo sent among the files of a project, in JPEG, PNG or WebP, was given by a public link with the place where it was taken. Visitors now get
  it without its position, its date, its camera nor its author. Links that exist are covered too.
- Someone who deleted their own account left their address in the activity log, on the line of the deletion. It goes with the rest, and the
  update removes those that were left.

### Breaking changes

- Nobody can create a public link until an administrator allows it, once, in **Settings > Server**. Links that exist go on working. A script
  that creates links gets the error 409 until then.
- When the daily copy of the database is switched off, the copies that are there are deleted after 30 days, those made with **Copy now**
  included. They were kept forever. Take elsewhere the ones that you want to keep before you update.

## 0.3.2 (2026-12-25)

### Features

- Bambu Lab printers can be followed, next to Klipper ones: **Settings > Printers** only asks for the address and the access code. It works
  on your network, without the cloud, and LAN mode can stay off. The code is only given to the printer that took it the first time. Tried
  with an A1 mini without an AMS.
- A print sent by Bambu Studio is recognised by the picture of its plate, whatever its name. Keep the 3MF in Slicebook. Those that are
  there already are read again after the update, in the background.
- The end of a print that Slicebook missed is still proposed when the printer shows it. If it does not say when it ended, neither does Slicebook:
  you type the date.
- The cost of a print says what it is made of: click on it, in the journal, in the window that corrects a print or in the
  **Parts list**. What a project cost in all says it too: filament, electricity, wear and preparation.
- The same plate sliced for two printers counts once in the **Parts list**. Both files counted, so an object cost twice its price
  and waited for a print on each printer. Now a print of either file makes it. Files that are there already do not change.
- Spools show all the colours of their filament, and no longer the first one alone: rings when one comes after the other, stripes when
  they run side by side. Silk, translucent, sparkle, marble and glow in the dark show too, from the catalogue of Spoolman or from the
  name of the filament. The prints that are written down already get the colours of their spools.

### Fixes

- The connection to a Bambu Lab printer asks for TLS 1.2 at least by itself, and no longer counts on the setting of Python. The image
  had it already, so nothing changes for your printer.

### Breaking changes

- None.

## 0.3.1 (2026-12-24)

### Features

- On a computer, the home page has the last prints and the last files side by side, at the same height. The printers at work have a
  line of their own above them, which is only there while one prints.
- A print of the home page opens its project at the top, on the file that was printed, and no longer in the middle of the page.
- On the page of a project, the prints show what was printed, and the notes come first.
- What one complete object takes is now the **Parts list** of its project, on the page, between the photos and the links. It was in a
  window that was hard to find.
- The status of a project can be changed under its title, without opening a window.
- The last files of the home page no longer have a button to write a print down. It is on the page of the project.
- A project with many prints shows the last four, and all of them on demand.
- When no object is complete yet, the project names the parts that are missing.
- Prints that were written down before **Cost** was switched on can get a cost, with the prices of today.

### Fixes

- A file that the disk refuses to give, for example because of the access rights of a NAS, is no longer said to be missing. The
  logs give the reason, and **Check now** tells both apart. A file that is really missing leaves a warning in the logs.
- A network share can deny, from memory, a file that is there. Slicebook now lists the folder before it says that a file is
  missing, and before it leaves one behind when it is deleted.
- When two versions cannot be compared because the server does not give one of the files, the page names that version, and no
  longer blames the device.
- A download that fails no longer replaces the page with a line of code: the page stays, and says why. On a shared page, an
  iPhone saved the error as if it were the file.
- **Export (zip)** says when a file is missing. It gave an archive that stopped in the middle, which some browsers kept as if
  it were whole.
- An update reads the sliced files again. One that the disk refused at that moment kept what the older version had found, for good.
  Slicebook now says so, asks for it again by itself, and reads those that were left aside.
- Objects of more than a million triangles can be compared: the page gave up before the end of the work.
- A project with all its parts could say that no object was complete. Prints without a cost now count, and so does a part that failed
  and was printed again from the project of the slicer.
- The bar of what a project cost is complete, even under one euro.
- The label of a new version goes away everywhere once it was read. Each browser, and each tab that was open, asked for it again.

### Breaking changes

- None.

## 0.3.0 (2026-12-24)

### Features

- The files of a project can be limited to one role, such as the sources or the sliced files. An icon and a label tell the
  role of each one.
- What a print costs and what it sells for are two things. A sliced file shows its cost and, if you set a margin or a tax,
  its selling price. **See the details** opens every amount, with the numbers behind it.
- The cost can also count the time you spend on each plate, and a share for the prints that fail. From 10 prints written
  down, the settings propose the share that your journal gives. A tax can be added to the price.
- The settings of Cost show what your prices give for one of your files, while you type.
- Each printer can have its own prices, in **Settings > Printers**: what you paid, its upkeep, the hours you expect from it and
  its power. Slicebook works out what an hour costs. The printers that your sliced files name are there by themselves, linked
  or not.
- Each filament of a file has its own price. With Spoolman, it is the one of the spool of the same material and colour. Without
  it, the settings of Cost have a price for each material that your files use. **See the details** has a line for each filament.
- A spool at zero in Spoolman is no longer free: the price of its filament counts, with a warning.
- A 3MF from a site of models often holds its cover and photos of the finished object. **Choose its picture** now proposes them,
  and the one you choose joins the photos of the project. 3MF files that are there already are read again after the update.
- A photo that stands upright, or a very wide one, no longer has to be cut in its middle: open it, and slide the frame over what
  small pictures should show. Lists, the search and public links follow.
- A file that was printed says so: how it went, the time and filament that it really took, and how far that is from what the
  slicer expected. Each plate that came out well has its date. The details of a file now say **Expected time** and
  **Expected filament**.
- A print can be filled in from the printer, even days later: **Fill in from the printer** shows its last prints, and takes the
  date, the time and the filament of the one you choose.
- When a print is written down, its spools are found much more often: from what was in the heads of a Snapmaker U1, then from the
  spool that Spoolman saw used around that print, and from the colour of the file last. The window says which, and when there is
  a doubt the likeliest spools come first in the list.
- **Prints** corrects or deletes a print, without a detour by its project, and shows what was printed.
- On a computer, the home page starts with the projects in progress, on one line. What waits for an answer is under them, next to
  the printers and the last files.
- The last prints of the home page take one line each, with their picture and the colours of their spools. A click leads to
  the print.
- When a printer works on something that Slicebook does not recognise, **Choose its project** says where it comes from. The print
  is then followed, and proposed at the end. Only administrators see the name of its file.
- A sliced file shows how it was sliced: layer, walls, infill and supports at a glance, and **See all the settings** for the
  profile, the temperatures, the speeds and the rest, with a mark on what you changed in the profile.
- A version can be compared with any older one, and no longer only with the one before: the arrow at the end of
  **Compared with** opens them, with their picture, their date and their comment.
- **The good version** says which version of a file is the one to share and to print, when it is not the last one. It opens first, and
  the list of projects and public links show it. When a print comes out well with another version, its window proposes it.
- **Print again** gathers what it takes to print something months later: the file, how it went, the spool and whether enough is left on
  it, the settings, the time and the cost. When a spool is too light, it names another one that has enough.
- A project says what one object comes to and what was spent in all, and how much of it was lost. Ten prints of the same figure
  no longer make it look ten times more expensive.
- When a part of a plate failed, a plan of the plate says which one: touch it, and only its filament counts as lost. What you stopped on
  the screen of a Klipper printer is ticked already. G-code files that are there already are read again after the update.
- The **Filament** page has **Statistics**: what your prints used, what it cost and what was lost, month by month, by filament and
  by material. The card of a spool says what it was used for in a year, and how long the rest lasts. Without Spoolman, the page is
  there from the first print that you write down, and names each filament by its material and its colour.
- Prints of the same file that ended well share one line on the home page: **Write all down** takes them at once.
- Slicebook can be installed as an application, on a phone and on a computer: its own icon, and no bars of the browser. It takes an
  address in https, and **Settings** say how to do it with your browser.
- Files can be sent without choosing a project first: drop them on the home page, or use **Add files**. They wait under **To sort**,
  where Slicebook proposes the project, the version or the new project that their name leads to, and says when you already have
  them. Only you see them.
- On Android, a file can be shared with the installed application. It waits under **To sort**.
- **One complete object**, under the cost of a sliced file and in the menu of a project, says how many times each file is printed
  for one object, and adds the hardware: screws, magnets, a bulb. It gives the time, the filament and, with Cost, what the object
  costs and sells for.
- When one print makes several objects, such as ten figures on a plate, say so on its file: **One print makes several**. Each object
  takes its share of the time, the filament and the cost, and a figure that failed leaves nine.
- Slicebook copies its database every day while it runs, with its key, in `data/backups/daily`, and keeps the last 7. There is no need to stop
  it for a backup any more: take that folder and the library elsewhere. **Settings > Backup** shows the last copy and makes one at once.
  When a copy is put back, the files that were renamed or deleted since go back to their place.
- **Check now**, in **Settings > Backup**, reads every file of the library again and names those that are missing or damaged. Two commands
  do the same for scripts: `backup` and `check-library`.
- **Draw the missing pictures**, in the menu of **Projects**, makes those of all the files that nobody opened yet, for example after an
  import. It says how many there are, and is not there when none misses.
- The list of projects can be limited to a tag, and put in order: last changed, last created, or from A to Z.
- Old versions of a note are kept. **Old versions**, in its menu, shows them, brings one back, or empties the history.
- When a file that you add to a project is there already, or in another project of yours, the window says where before it adds it.
- When the server cannot be reached, the page says **Offline** instead of showing what may have changed, and comes back by itself.
  Nothing that was being typed is lost, and nothing of the library is kept on the device.
- The plates of a project that is not sliced yet show their filaments, by material and by colour, painted ones included. When
  such a print is written down, its spools are looked for. For Bambu Studio, OrcaSlicer and Snapmaker Orca.
- Two versions of a sliced file are compared down to their last setting. Only what changes is shown: if it is the infill, you only
  see the infill. Files that are there already are read again after the update.
- Files given by a public link no longer hold the names of your own profiles: they take the one of the official profile that each
  comes from. The page of a file says when it contains such names.
- The picture of a plate fills its place: the empty room that slicers leave around objects is cut. Files that are there already
  are read again after the update.

### Fixes

- On a small computer screen, the top bar no longer goes out of the page in French.
- In French, a line no longer starts with a colon or a question mark that was left alone.
- A line no longer ends between a number and its unit.
- The home page and the list of projects no longer fail for a member when a project is created while they load.
- Everything that is erased for good, or takes an access away, now asks first and says what goes: a printer and its prices, a
  public link, an API token, an invitation, a saved password, a member of a project, an account that is disabled, the
  two-step sign-in of someone. Prints, photos and links of a project ask too, and say that the trash keeps them.
- On a phone, a double tap on a button that deletes also answered the question that opened under the finger.
- A shorter life for the trash or for the activity log warns that what is older will be erased.
- The role of a member that the server refuses to change no longer looks changed.
- The price of a filament in Spoolman was divided by the weight of the spool, even when that was not the same. Each price now goes
  with its own weight.
- **Your hourly rate**, in the settings of Cost, replaces **An hour of your work**, which did not say what to type.
- When a file was made from another one with a long name, the button that changes it was out of sight.
- An open list no longer has the colour of the field that it covers.
- A tab that was open during an update could stay on its page, whatever was chosen. It now goes on with the new version. Tabs
  that were open before this one have to be loaded again, once.
- On a phone, the search opened before the page was there closed by itself.
- Colours are compared as the eye sees them: a brown is no longer taken for a burgundy, and the red of a slicer finds a red spool.
- A print whose spool was deleted or archived in Spoolman shows the name of that spool when you change it, and no longer
  its number.
- A new spool that got the number of a deleted one in Spoolman no longer gets its prints.
- A spool whose weight already counts the print is no longer said to be too light for it.
- A file added to a project while it prints is now recognised on the home page, without waiting for the end.
- When a print is written down with a spool, its colour, its name and its weight are on one line, whatever is said under them.
- Dragging the picture of a sliced file, or any other of the page, no longer proposes to add it to the project.
- The scroll bar of a long window no longer hides its round corners.
- Importing a project that Slicebook exported checks it: files that are missing are told before, and versions that are no
  longer what was exported are named after. Their originals are never erased.
- Closing the tab while files or photos are being sent asks first, on browsers that can. Those of an iPhone cannot.
- Pressing **Save** right after typing a tag could do nothing: adding the tag moved the button away.
- A project of PrusaSlicer downloaded from a public link made PrusaSlicer stop when it was opened.
- A project of PrusaSlicer says its printer and the height of its layers, like those of the other slicers.
- A 3MF of OrcaSlicer says that it comes from OrcaSlicer, and no longer from Bambu Studio. A G-code of Bambu Studio says
  where it comes from. This is for files sent from now on.
- Files that are downloaded keep their name with programs that do not read names in every language.
- Slicebook waits for its daily clean-up, or its search for a new version, before it closes its database and stops.
- The icon is sharp in the tab of a browser, where its layers ran into each other.

### Breaking changes

- The margin is now a part of the selling price: at 50 %, what costs 10 sells for 20, and no longer for 15. **Yours is
  converted by the update, so your prices stay the same**: 50 % becomes 33.3 %.
- In the API and in exports, `cost.total` no longer holds the margin. The selling price is in `cost.sale`.
- Slicebook no longer tells Spoolman what a print used: it only reads it. The weight of a file knows nothing of a purge by hand,
  nor of a filament that was cut, so what was left on a spool became wrong. What was sent before the update stays in
  Spoolman, and is corrected there. In the API, the spools of a print have no `told` any more.

## 0.2.0 (2026-12-23)

### Features

- Choose what stands for a project in lists and in the search: one of its objects, plates or photos, from the menu of
  the project. An object that is chosen also opens first, there and on public links.
- **Lay it down**, for objects that stand on their side because their CAD program, such as SolidWorks, has another idea of
  what is up. Each click lays a version on another side, in its picture, its size and public links too. Files do not
  change, and two versions are compared as they lie.
- SolidWorks and FreeCAD files show the preview they hold, and say what they were made with, their material, their mass and
  their variants. Those that are there already are read too. An export can be tied to the one that it comes from.
- Notes are written in a large window, with buttons for bold, italic, headings, lists, quotes and links, and what they
  become next to the text. Enter goes on with a list, and Ctrl+B, Ctrl+I and Ctrl+K do what they usually do.
- **Settings > Logs**: what the application did and what went wrong, on the server and in the pages, with four levels of
  detail. Lines are filtered, emptied, and exported as a text that is seen before it is shared, ready for a report on
  GitHub. They hold no address, no username and no file name, and delete themselves after 14 days.
- **Stay signed in**, a choice when signing in: 30 days after the last visit, 90 at most. Without it, closing Slicebook
  signs out, for a computer that others use. Browsers that are signed in already stay so.
- The key of a browser that stays signed in changes every day. A copy that is used later closes the session, and the
  activity log says so.
- The browsers that are signed in are listed in the account, and signed out one by one. The password is asked again
  before a token is made, someone is invited or an account is changed.

### Fixes

- A click next to a window no longer closes it when it holds a form, which lost what was typed and stopped the files
  being sent. The cross and Escape still do, and ask first while files are being sent.
- Forms take the whole width of their window, instead of leaving a gap on the right.
- The sign-in page says what to do when the only administrator lost a password or a phone: a command on the server, which
  needs no username any more. `two-step-off` is new, and a new password ends the wait after too many attempts.
- On a Synology NAS: the guide says which user and which group to give, and the container writes for real before it starts.
  When it cannot, it says why. The commands of the container run as that user too.
- Comparing two versions looks only at what changed: 0.3 second instead of 22 for the same detailed shape, and 1.5 instead
  of 24 when a detail changed. When only the colours did, it says so and keeps them on screen.
- A 3MF that lost its colours when it was exported says so, with its preview next to it. The colours seemed to vanish once
  the object was loaded.
- The date of a print in the trash is the one of your time zone, and no longer of the server.
- The menu of a project no longer offers to give access to people when nobody else has an account.
- The trash is in a menu next to the title of the projects, with the import of folders, and no longer below the list.
- Long file names go to the next line after a sign, and no longer in a word, on public pages too.
- When the sign-in in front of Slicebook has ended, such as Cloudflare Access or Authelia, the page says so and offers to
  sign in again, without losing what was being typed. It said that the server did not answer.

- The logs of the container stop at 10 MB. Docker has no limit by default: add the `logging` lines of the new
  `compose.yaml` to yours.
- Errors in the logs of the container no longer hold the message of the error, which could name a file, and are written
  once instead of twice. Requests that are refused say why, and those that only read are left out unless you want them.

### Breaking changes

- None.

## 0.1.0 (2026-12-22)

### Features

- Foundations: container image for amd64 and arm64, health check at `/api/v1/health`, interface in
  English and French with light and dark themes, public pages confined to `/s/`.
- Visual direction: grey stage, one yellow for actions, Archivo served by the application
  (`docs/DESIGN.md`).
- Accounts: installation with a setup code, sign-in with an optional two-step code, three roles,
  invitations and forgotten passwords through one-time links, export and deletion of one's data.
- Pages seen before signing in show a printed object next to the form, and fit phones, tablets and
  wide screens.
- Passwords need 8 characters, and an indicator says whether a new one is weak, medium or strong.
- Settings take one line each, and their forms open in a window.
- API tokens with rights and an end date, and an activity log that deletes itself.
- Projects: files with numbered versions, comments, restoration, notes in Markdown, photos, links and
  people with three roles. Everything is also readable in the `library` folder.
- Home page: projects in progress, last files, and last prints for those who write them down.
- Optional print journal: result, cause, photos, and what the file already says. Nothing is written by
  itself, and administrators can switch it off.
- Objects in three dimensions (STL, OBJ, 3MF with the colours of Bambu Studio and OrcaSlicer), in the
  colour of their filament, and at the same scale in the library.
- Comparison of two versions: added and removed matter, volumes, sizes, time and weight.
- Sliced files (G-code, binary G-code, sliced 3MF) say their time, their weight, their plates and
  what personal data they hold. They can be tied to the versions they were made from.
- Trash: what is deleted can come back for 30 days, an adjustable duration, or be erased at once.
- Large files are sent in pieces that adapt to the proxy, and go on after a lost connection.
- Photos lose their position and every other trace of the camera before they leave the browser.
- An API token can be limited to one project.
- Public links to a project or a version, with an end date, a password and a number of downloads. Files
  are given without what they say about people, and a link that stopped answers like an unknown one.
- Search in titles, tags, files, comments, notes and links, from a bar at the top of every page, with
  their pictures. Projects have tags.
- A file that is sent can become a version of another one, whatever its name, which is kept. The obvious
  is proposed: `arm_v2.stl` goes to `arm.stl`.
- A public address in the settings, for links that are made at home and opened elsewhere.
- A small copy of the database is kept before an update that changes it, never more than 3.
- Export of a project as a zip, and import of existing folders, whose `_v1` and `_v2` become versions.
- Integrations, all optional, switched on in the settings without a restart. Spoolman: pick a spool when
  a print is written down, and it learns what was used, once. Costs: filament, electricity, wear and
  margin, for sliced files and for prints, with one of your files as an example in the settings.
- Pages use the whole width of a large screen, with lists and settings in columns.
- Filament page: the spools on their shelves, with their colour and what is left of them, by place, colour or
  weight. A card says the rest, where another one waits, and opens the spool in its manager. The page is
  there while an integration knows the spools, such as Spoolman.
- Printers with Klipper, such as the Snapmaker U1, read through Moonraker and never commanded. The home
  page shows those at work, recognises the files of projects, and offers to write their prints down.
- Files open in a slicer in one click, from a computer: Snapmaker Orca, OrcaSlicer, Bambu Studio, Cura,
  ElegooSlicer and QIDI Studio. The address that the slicer gets works for 5 minutes, for that file only.
- New versions are announced to administrators who want it, with what changed since theirs and what has to be
  done first. GitHub is only asked after a yes, by the server, once a day.
- What the version in use changed can be read in Settings > Server, without asking anyone.
- Commands in the container: `setup-code` and `new-password`.
- Documentation in `docs/`, with pictures of the real application: install, update, back up, proxies, every part of
  Slicebook, the API, and how to write an integration. Eight example projects can be imported for a first look.

### Fixes

- None.

### Breaking changes

- None.
