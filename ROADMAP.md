# Roadmap

Where Slicebook goes, what it does today, and the version that brought it. The [changelog](CHANGELOG.md) has the details, with
the fixes.

## The goal: 1.0.0

1.0.0 will be the first stable version. It comes when all of this is true:

- [ ] Three months in a row without a bug that loses or damages data
- [ ] An update tried from every published version, and a backup restored for real
- [ ] Klipper and Bambu Lab printers followed day after day, Safari included
- [ ] At least five instances run by other people. Slicebook counts nobody, so
      [tell us about yours](https://github.com/WorldOfGZ/slicebook/discussions)
- [ ] The API and the format of exported projects declared stable

Until then, the numbers start with 0 and things move fast: keep a [backup](docs/backup.md), and read what changed before an
[update](docs/update.md).

## Next: 0.4.0

No date is promised. Something you miss?
[Say what you are trying to do](https://github.com/WorldOfGZ/slicebook/issues/new/choose).

- [x] A spool found faster when a print is written down: its colours in the list, and a search
- [x] A sliced file sent straight from OrcaSlicer
- [x] The settings that worked with each filament, from the prints that went well
- [x] A list of what to print next, with the filament that it takes and what is left. Nothing is sent to a printer
- [x] A label with a QR code, for a box or an object, that leads to what it takes to print it again
- [x] The author and the licence of a model, shown when it is shared
- [x] The room that a project takes, and what is left on the disks of the data and of the library
- [x] An import that says no to a project written by a newer version, instead of losing a part of it
- [x] Updates from every published version, tried before each release

## Then: 0.5.0

- [ ] Screws, inserts and other parts shared by all projects, each with one price, a reference, a link and a category

## Versions

| Version | Date | In short |
| --- | --- | --- |
| 0.1.0 | 2026-12-22 | The first one: projects, versions, comparison in 3D, public links, print journal, Klipper, Spoolman |
| 0.2.0 | 2026-12-23 | SolidWorks and FreeCAD previews, a larger editor for notes, logs made to be shared |
| 0.3.0 | 2026-12-24 | Everything it takes to print again: settings, costs, the good version, daily copies, an application to install |
| 0.3.1 | 2026-12-24 | Clearer home and project pages, and files on a NAS that are no longer wrongly said to be missing |
| 0.3.2 | 2026-12-25 | Bambu Lab printers, and spools drawn with all their colours |

## Done

### Projects and files

- [x] Projects with files, notes in Markdown, photos, links, tags and a status (0.1.0)
- [x] Numbered versions that are never overwritten, with comments (0.1.0)
- [x] A library of plain folders, readable without Slicebook (0.1.0)
- [x] Import of existing folders, and export of a project as a zip (0.1.0)
- [x] Search in titles, tags, files, comments, notes and links (0.1.0)
- [x] A trash that keeps what was deleted for 30 days (0.1.0)
- [x] Old versions of notes (0.3.0)
- [x] Files sent first and sorted later, also shared from an Android phone (0.3.0)
- [x] A warning when the same file is already there (0.3.0)
- [x] The list of projects limited to a tag, and in the order you choose (0.3.0)

### Objects in 3D

- [x] Viewer for STL, OBJ and 3MF, with the colours of Bambu Studio and OrcaSlicer (0.1.0)
- [x] Comparison of two versions on the object itself: added, removed, volumes, sizes (0.1.0)
- [x] Previews of SolidWorks and FreeCAD files (0.2.0)
- [x] Comparison with any older version (0.3.0)
- [x] Pictures of all the files that nobody opened yet, in one go (0.3.0)

### Print again

- [x] Time, filament, plates and printer read from sliced files (0.1.0)
- [x] Files opened in a slicer in one click, from a computer (0.1.0)
- [x] Settings of the slicer, read and compared (0.3.0)
- [x] The good version: the one to print and to share (0.3.0)
- [x] One window with all it takes to print something again (0.3.0)

### Print journal, optional

- [x] Prints written down by hand, with their result, spools and photos (0.1.0)
- [x] What failed on a plate, object by object (0.3.0)
- [x] Several prints written down at once, or filled in from the printer (0.3.0)
- [x] Statistics of filament, by month, filament and material (0.3.0)

### Costs, optional

- [x] Filament, electricity, wear and margin (0.1.0)
- [x] Preparation time, failed prints, tax, and a selling price apart from the cost (0.3.0)
- [x] Prices for each printer and for each material (0.3.0)
- [x] What one complete object takes and costs, hardware included (0.3.0)
- [x] Several objects made by one print (0.3.0)
- [x] The same plate sliced for two printers, counted once (0.3.2)

### Printers and spools, optional

- [x] Klipper printers, read through Moonraker and never commanded (0.1.0)
- [x] Spools of Spoolman on their shelves (0.1.0), only read since 0.3.0
- [x] Bambu Lab printers, read on the local network without the cloud (0.3.2)
- [x] Spools with several colours and finishes (0.3.2)

### Sharing and accounts

- [x] Public links with an end date, a password and a number of downloads (0.1.0)
- [x] Files cleaned of what they say about you, for whoever opens a link (0.1.0)
- [x] Accounts without an e-mail address, roles, invitations and two-step sign-in (0.1.0)
- [x] API with tokens, which can be limited to one project (0.1.0)

### Running it

- [x] One container for amd64 and arm64, on a home network or behind any proxy (0.1.0)
- [x] English and French, light and dark, from the phone to the large screen (0.1.0)
- [x] New versions announced to administrators who said yes (0.1.0)
- [x] Logs without addresses, usernames or file names, ready for a report (0.2.0)
- [x] A copy of the database every day, without stopping (0.3.0)
- [x] A check of every file of the library, on demand (0.3.0)
- [x] An application to install on a phone or a computer (0.3.0)
