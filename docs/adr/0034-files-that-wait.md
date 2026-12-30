# 0034 - A file can wait for its project

Accepted, 2026-12-24. Follows [ADR 0011](0011-privacy-by-design.md) and [ADR 0014](0014-uploads-in-pieces.md).
Completed by [ADR 0052](0052-nothing-crosses-from-one-project-to-another.md).

## Context

Adding a file meant that its project was open already. A model found on a phone, or five files that come out of CAD at once, ask
for the opposite: keep them now, and say later what they are. The name of a file often tells where it goes, and Slicebook knows
the names that a project already has.

## Decision

- **A file can be sent without a project.** It waits on the home page of the person who sent it, under **To sort**, until they give
  it a project or take it away. Nothing is erased by itself, and there is no notification.
- **Slicebook proposes, people decide.** `arm_v4.stl` leads to version 4 of `arm.stl`, or to a project of that name, or else to a new
  one. Only the obvious is proposed. When a name leads to several places, none is chosen. No file is ever sorted without a click.
- **Nobody else sees them**, administrators included: neither the file, nor its name, nor that there is one. They are in what
  each person can download about themselves, and go with the account when it is deleted.
- **The same content is found by its fingerprint**, in the projects that this person can see. The line then says where it is.
- **They are in the library at once**, in `_waiting`: a file that has fully arrived is a file on the disk, as everywhere else in Slicebook
  ([ADR 0004](0004-readable-library.md)). No project can have this folder, because their names never start with an underscore.
- **A sorted file keeps its identifier.** The waiting line becomes the version, with what was read in the file and its picture. Asking
  twice, after an answer that was lost, does it once. The file is copied to its project and checked before it leaves `_waiting`.
- **Its picture is drawn on the home page**, out of sight and one at a time. [ADR 0016](0016-browser-draws.md) stands: the server does not
  read geometry. The part that draws is large, so it is only fetched when a file has no picture yet, and never for a file
  of more than 60 MB, that its project draws when it is opened.
- **A phone can share files with the installed application.** The browser gives them to its own script (`frontend/offline/sw.js`), which
  holds them in memory for two minutes at most, until the page asks for them. Nothing is written on the device.
- **Only the installed application takes what is shared.** Any site can send a form to that address, with a file of its choice in it.
  In a tab of the browser, the files are dropped without a word.
- A browser that lost its script sends the shared file to the server, which reads nothing of it and opens the home page. The page
  then says to share it again.

## Consequences

- Sharing takes Chrome on Android, and an address in https where Slicebook is installed. An iPhone does not offer it to web
  applications. Everywhere else, the button and dropping files on the home page do the same.
- A backup of the library holds the files that wait. Without the database, their folder is still readable, and says nothing of who sent them.
- Whoever only views projects has nothing to sort, and sends nothing.
- Going back to the version before leaves these files in `_waiting`, where nothing shows them any more.

## Alternatives

- **A hidden project, called Inbox**: it would show in searches, exports, permissions and counts, and every rule would need an exception.
- **Keep them in `/data` until they are sorted**: a complete file that is not in the library is a file that people do not find.
- **Sort by itself when the name is clear**: a wrong guess is a version too many in a project, that nobody notices.
- **Keep shared files on the phone until they are sent**: they would survive a closed page, and stay on a device that may be lent.
