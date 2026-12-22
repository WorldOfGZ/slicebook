# Changelog

New entries go under `[Unreleased]`, one or two lines each. Versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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

- An update of the database could delete the files, notes and members of every project from it (never
  from the library folder). Updates now keep every row, and one that fails changes nothing.
- Large objects open at once, also on a phone and on public pages, from a light copy that the first
  opening leaves on the server: 0.4 MB instead of 32. Their picture and a percentage show meanwhile.
- Turning an object no longer makes its shadows flicker, and the graphics card has far less to do.
- The files of a project have their own list, which no longer grows with their number, and long names
  no longer make a page wider than the screen.
- Files can be dropped on a project page and on the window that sends them, and the page says so.
- The list of files says how many plates and objects each one holds, and has a menu to change or delete
  it.
- The warning about plain HTTP is in Settings > Server, no longer on every page. Sharing over HTTP
  explains first what it means.
- A photo that is not 4:3 no longer covers the title of its project in lists.
- Tags are added and removed one by one, and those of other projects are offered.
- An object can take the whole screen, where every gesture is for it: turn, zoom, move.
- Comparing two versions is faster, shows how far it is, and starts again when a phone stops it.
- Help texts open in a small panel, instead of running across the page.
- Words typed in the search bar while the page still loads are kept.
- The container output no longer holds the addresses that integrations ask, nor the files of a printer.
- A print remembers which manager its spools come from: another one can take over without a mix-up.
- Files of public links lost most of what they say about people, but not all of it: names written in another
  way in a 3MF, properties of an office document, photos used as textures, people and dates in the data of a
  STEP. Copies made before are made again.
- A public link stops working when who made it does not own the project any more, or is disabled.
- A 3MF or a STEP made on purpose could keep the server busy for minutes when a visitor of a public link asked for
  it. Some names of authors also stayed in 3MF files whose text holds tags. Copies made before are made again.
- A token, even of an administrator, cannot change accounts, invite people or reset a password any more.
- A photo of a few hundred bytes could fill the memory and stop the server. Photos are now opened by a process
  of its own, like sliced files.
- A request with an endless header could fill the memory, without an account. It is cut after 64 KB.
- The database can only be read by the application on the host, and its errors no longer write data to the logs.
- Large libraries stay fast: with 12000 versions, a search takes 0.1 second instead of 1.1, and the last files
  0.02 instead of 0.5.
- A search from the page of a project opens the file that was found, also when it is in the same project.
- A note that is opened again shows its text as it is now, and not as it was when the page was loaded.
- The list of folders to import no longer fails while one of them goes away.
- A version that was just added no longer vanishes from the page until it is loaded again, when the picture of the one
  before was still on its way. It was always safe on the server.
- An object that is compared before it is loaded no longer stays out of sight.
- The last files of the home page follow the dates that they show, also after an import of old folders.
- Comparing two versions tells the right volumes for objects made of several bodies that touch or overlap.
- The application no longer sends `Strict-Transport-Security`, which could lock out other services of the same
  name. It is up to the proxy that holds the certificate.
- Every Python package of the image is checked against a fingerprint, those that others bring along included.

### Breaking changes

- None.
