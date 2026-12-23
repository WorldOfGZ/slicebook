# Projects

A project holds the files of an object, all their versions, your notes and your photos.

## Find a project

![Eight projects, their objects drawn at the same scale](images/library.webp)

**Projects** lists those that you can see. Objects are drawn at the same scale, so that a clip looks smaller than a
lamp: **Fitted** makes them all as large as their frame. **Projects shown** filters by status.

The first object stands for its project. When it says little, open the menu of the project, then **Choose its picture**:
any object, plate or photo will do. An object that is chosen also opens first on the page of the project and on its
public links. An object that nobody opened yet has no picture: it is drawn once you choose it.

A 3MF from a site of models often brings its cover and photos of the finished object. They are proposed there too, under
the name of the file. The one you choose joins the photos of the project.

Small pictures are all of the same shape, so a photo that stands upright, or a very wide one, is cut. Open it, and
slide the frame over what you want to show. It opens by itself when you choose such a photo for the project. Lists, the search
and public links follow. **Centre** goes back to the middle.

The search bar, at the top of every page, looks in titles, tags, files, comments, notes and links. All the words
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

Each plate shows its filaments, by their material and their colour. The 3MF of Bambu Studio, OrcaSlicer and Snapmaker Orca
tell them before slicing too, painted ones included. What each one weighs is only known once the plate is sliced.

![A G-code: the print that came of it, its time, its weight, its cost, its settings, and the version that it was made from](images/sliced-file.webp)

An object stands on its side? Some CAD programs, such as SolidWorks, have another idea of what is up. **Lay it down** turns
it by a quarter, and **Another side** tries the others, for everyone who looks at this version. **As in the file** comes
back. The next version starts the same way. The file itself does not change: lay the object down in your slicer as well,
or give SolidWorks an output coordinate system whose Z goes up, in the options of the export.

An export can be tied to the CAD file that it comes from: **Say which**, on the line **Made from**. You then know which one
to open to change the object. Slicebook cannot turn a SolidWorks file around nor convert it: only SolidWorks can.

Next to the number of files, a small list limits them to one role: the sources, for example, or the sliced files. It is
there as soon as a project has two roles.

The three dots next to a file rename it, correct its role, or delete it. **Colour** is the one of the filament that
the object is meant for.

### Print settings

A sliced file, or the project of a slicer, shows the height of its layers, its walls, its infill and its supports. **See all the
settings** opens the others: the profile, the seam, the brim, the temperatures, the speeds and the filaments.

![The settings of a print: its profile, and what was changed in it](images/print-settings.webp)

- **changed** marks what departs from the official profile. This is what to set again in the slicer. PrusaSlicer does not say
  it, so nothing is marked in its files.
- A changed setting that Slicebook has no word for is listed under **Other settings that were changed**, with the name that the
  slicer gives it.
- When some objects have settings of their own, the page says how many, and the window which ones.

They are read in the files of OrcaSlicer, Bambu Studio, Snapmaker Orca, PrusaSlicer and the slicers made from them. A G-code of
Cura only gives the height of its layers. A 3MF that you save in PrusaSlicer has them too, before it is sliced.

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

## Notes, photos and links

- **Notes** are written in Markdown, with buttons for those who do not know it. What they become shows next to the text,
  or behind **Preview** on a small screen. They are also files of your [library](library.md).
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

Nobody else sees the project, except administrators.

## The trash

What you delete goes to the trash for 30 days, then is erased from the disk. **Trash**, in the menu next to the title
of the list and of each project, brings it back or erases it at once. **Settings > Server** changes the duration.

Files in the trash still take room on the disk.
