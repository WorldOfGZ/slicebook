# Library

Your files are ordinary files, in folders that make sense without Slicebook:

```
library/
  desk-lamp/
    arm.step/
      v001_arm.step
    arm.stl/
      v001_arm.stl
      v002_arm.stl
    _notes/assembly.md
    _attachments/
    _slicebook.json
```

- Each file has a folder, with all its versions.
- `_notes` holds your notes, `_attachments` your photos.
- `_waiting`, next to the projects, holds the files that nobody [sorted](projects.md#files-without-a-project) yet.
- `_import` is where you put the folders to [import](#import-folders). `.trash` holds what was deleted, and `.incoming` the files on their way.
- `_slicebook.json` holds what names cannot say: comments, dates, prints, links, supplies, the good version of a
  file, how many of it an object takes, what stands for the project.

**Look, copy, but do not change anything there by hand.** Slicebook knows its files by their place: one that is
renamed or moved is missing until it is put back. A note that you edit there is overwritten by the next change. Files of
your own are left alone. A [check](backup.md#check-the-library) lists what is missing or damaged.

### Names

The folder of a project is named after its title when it is created, and moves when the title changes: "Desk lamp" is `desk-lamp`. When the name is taken, the next one is
`desk-lamp-2`. Files keep theirs, without the signs that some systems refuse, such as `:` or `?`, and cut after a hundred characters or so. The number in
front, `v001_`, is the one of the version. It is never given twice, even when a version is deleted.

The same file in two projects is there twice, and takes twice the room.

## Import folders

To bring in what you already have, without sending files one by one:

1. Copy your folders into `library/_import`, one for each project.
2. As an administrator, open **Settings > Import**, or **Import folders** in the menu of the list of projects. Each
   folder is listed with what it would become.
3. Choose **Import**, check the title, and start. It goes on without you.

![Folders that wait to be imported, with what each one would become](images/import.webp)

| In the folder | Becomes |
| --- | --- |
| `arm_v1.stl`, `arm_v2.stl` | One file, `arm.stl`, with two versions |
| `.md` and `.txt`, up to 200 KB | Notes |
| `.jpg`, `.jpeg`, `.png` and `.webp` | Photos, without their position |
| Anything else | Files |

- **The title** is the name of the folder. You can change it before you start.
- **Versions** are recognised by the end of the name: `arm_v1`, `arm v2`, `arm-version 3`. The numbers must all be different. `arm_final.stl` and `arm_old.stl` are two
  files: put a number on them first, or add one as a version of the other afterwards.
- **Subfolders** are read too, and everything goes into the same project. Two files with the same name in two subfolders both come, and one of them gets the name of
  its folder.
- **Left out**: hidden files, `Thumbs.db`, `desktop.ini`, `__MACOSX` and symbolic links.
- **At most 5000 files** for one project: those at the top of the folder first, then those of each subfolder, from A to Z. The list says how many would
  stay, before you start and once it is done. Divide a larger folder into several. If you erase the originals, those that stay are the ones that were not
  imported: import the folder again, and they become another project.
- Folders are imported one at a time. The others wait for their turn.

Files are copied, and the originals stay in `_import`: they take twice the room until you delete them.
**Erase the originals once they are copied** does it for you. A file whose content does not match its extension is
left aside, and named.

## Export a project

**Export (zip)**, in the menu of a project, gives the same folder as above in one archive, with every version. Unpack
it into `library/_import` of any instance and import it: its history comes back. The names of accounts are not in it. The archive has the
title of the project, and not always the name of its folder, which may end with a number when two projects have the same title.

What comes back is checked. A file that the export names and that is not in the folder is told before you start, for
example when the archive was not fully unpacked. A version whose content is no longer the one that was exported is
imported, then named so that you can look at it, and its original is never erased.

Supplies come back with their price, their reference, their link and their category. When yours has one with the same name, it keeps what it
says, and only takes a price if it had none.

An export from a newer Slicebook than yours is not imported: what is new in it would be lost without a word. Its folder
stays as it is. [Update](update.md) your Slicebook, then import it.
