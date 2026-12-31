# Privacy

This page is for people who run Slicebook. It lists the personal data the application handles, why,
where, and for how long. Whoever runs an instance is responsible for its data. The project never
receives any.

If other people use yours, tell them who you are: **Who to contact**, in Settings > Server, is shown to everyone with an account, to
whoever is invited, and on public pages. It is up to you, and empty until you fill it in.

The principles are in [ADR 0011](adr/0011-privacy-by-design.md). This list describes **what exists
in the code today**, and grows with it.

## Stored by the server

All of it is in `/data`, in the database unless stated otherwise. Files, notes and photos are in
`/library`.

| Data | Why | Kept |
| --- | --- | --- |
| Username | Sign in, and tell people apart. No e-mail address and no real name are asked for. | Until the account is deleted. A disabled account is kept too, without limit |
| Password | Sign in. Only an Argon2id hash is stored. Its strength is worked out in the browser, and neither sent nor stored. | Until it is changed |
| The last version of Slicebook whose changes an administrator read | Tell them once, whichever device they use | Until the account is deleted |
| Who runs the instance, and how to reach them, **only when an administrator wrote it** | Tell people who to ask. Shown to every account, to whoever is invited, and on public pages | Until an administrator changes it |
| Two-step secret and recovery codes | Check the second step. The secret is encrypted, the codes are stored as fingerprints. | Until two-step sign-in is turned off |
| Sessions: fingerprints, whether to stay signed in, the dates of opening, of last use, and when the password was last typed | Recognise a signed-in browser, and a copy of its key. Neither its address nor its name is stored. | Until signed out. At most 30 days after the last use and 90 days in all, or 1 hour after the last use without **Stay signed in** |
| API tokens: a fingerprint, a name, the rights, the dates of creation, expiry and last use (to the day) | Let a script or a slicer in, and show which ones still serve | Until revoked, or the account is deleted |
| One-time links: a fingerprint, their purpose | Invite someone, or replace a forgotten password | Until used or revoked, 7 days at most for an invitation and 1 day for a password |
| Public links: a fingerprint, the project, a name chosen by their owner, the dates of creation and end, the password as a hash, the number of downloads, and who created them | Share a project, and show what is open. **Nothing is kept about visitors.** | Until withdrawn, or the account of their creator or the project is deleted. An expired link stays in the list until then, and so do all of them when public sharing is stopped |
| Cleaned copies of shared files, in `/data/pictures` | Give them without personal data | 7 days, then made again if they are asked for |
| Activity log: action, account, date, **address of the client**, titles of deleted projects and files, a username that was replaced | Notice an intrusion or a mistake. Only administrators see it. | 90 days, adjustable in Settings > Server. The name, the address and the details go sooner, with the account that they are about |
| Logs: what was asked of the server and how it went, errors of the server and of the pages, in `/data/logs`. **No address, no username, no file name**, see [below](#logs) | Understand a problem, and show it to someone who helps. Only administrators read them. | 14 days at most, and the last 2 MB. Emptied at any time in Settings > Logs |
| People of a project, and their role | Decide who sees it. Its people and the administrators read these names. | Until they are taken out, or the account is deleted |
| The name a file had when it was sent as a version of another one | Find it again under the name it has on a computer. Not shown on public pages. | Until the version is deleted |
| Who sent a version | Tell a team who to ask. Shown with the username of the moment. | Until the version is deleted, see the next line |
| Who made each project, file, note, photo, link, print, item and category of the supplies, who took one in a project, who asked for a print, and who let someone in | Give everyone [their data](#export-and-deletion). Not shown, except in the lines of this list that say so | As long as the thing itself. Once the account is deleted, an identifier without a name is left. It says nothing but when the account was created |
| The author of a model, its licence and its page, **only when someone wrote them** in the project. Shown to its people and on its public links, written in its `_slicebook.json` and in its export. A 3MF may propose the name of its author: it is read when someone opens the window, and not kept | Name who made it, as many licences ask | Until someone empties it, or the project is erased |
| Files, notes, links | What Slicebook is for. Kept as they were sent: a 3MF may name its author. | Until they are deleted, then in the trash |
| What a note said before each change, and when. **Not who changed it.** Shown to those who can change the note, and never on a public page, in an export or in `/library` | Bring back a paragraph that was deleted | Until the note is erased, or someone empties its history |
| Supplies: name, category, reference, link, price. **Every account sees them**, with the projects that take them among those that it sees, and only how many others do. What was typed in a project before 0.5 is on this list too. Never on a public page. The server does not visit the link | Say once, for every project, what something is and costs | Until someone deletes it, once no project takes it |
| What a project takes of the supplies, and how many. Never on a public page | Know what a complete object takes, and costs | Until it is deleted, then in the trash, with what was known of it |
| The build sheet of a project: for how many objects, which prints are ticked, how many of each item someone has, and since when it counts. **Never who ticked it.** Not on a public page, nor in an export or in `/library` | Know what is left to print and to buy | Until everything is unticked, or the project is erased |
| What a sliced file says: time, filament, printer, the names of the objects of each plate, their weight and their outline, a fingerprint of the picture of each plate, and **which kinds of personal data it holds** (account, author, dates, folders, names of profiles). That data is not copied, except the next line. | Show it, and warn before sharing | Until the version is deleted |
| The settings of a print, with the **names of the profiles** it was sliced with, which people sometimes name after themselves. What was painted on its objects, as a fingerprint, and where it stops, with the **message** that someone wrote for a pause. Only the people of the project read them | Print again, and tell what changed | Until the version is deleted |
| Pictures, sizes and light copies of objects, in `/data/pictures`. A light copy holds a shape and colours, nothing else. | Show the library, and large objects on small devices | Until the version is erased |
| The photos that came in a 3MF, up to 24, in `/data/pictures`. Written again as every photo, without their names, which can lead to an account of a social network | Propose them as the picture of a project | Until the version is erased |
| Prints: date, result, cause, printer, time, filament, the names of the objects that failed, remarks, photos, and who wrote them down | Print again what went well, and add up the filament that they used. **Nothing is written by itself**, and administrators can switch the journal off. | Until they are deleted, then in the trash |
| Settings of integrations: addresses, prices, those of each material too, and passwords, which are encrypted | Reach what an administrator chose | Until they are changed. A password is forgotten when its address changes |
| What is to be printed: the version, its plate, how many times, when it was asked for and who asked. Who asked is not shown | Not forget it, and see whether there is enough filament | Until it is printed or taken off the list, or its version is deleted |
| Printers: name, address, an encrypted key or access code, the number of the last job looked at. A Bambu Lab printer has no such number: Slicebook makes one, which says nothing of the name of the print. Of its serial number, only a fingerprint is kept, so that no other printer gets the code. If you give them: the name that files give it, its price, its upkeep, its hours, its power | Read what they are doing, and count what they cost. **What they do is not kept.** The name of a job that comes from no project is shown to administrators only, and never saved. If someone says which project it comes from, that choice stays until the job ends. Those that files name are listed without being saved | Until they are forgotten |
| Offers: the file of a project that a printer finished, when, how long, how much filament, the objects that were stopped on the printer, and the brand, material and colour of what was in it | Propose to write the print down, with its spools | Until someone answers, 7 days at most |
| Spools of a print, what it cost and its selling price: name, material, colours, finish and weight of each filament, the prices of that day, and the printer if it has its own | Know what it took. Spoolman may forget a spool, the print does not | Until the print is deleted, then in the trash |
| Photos | Show the result. Only the picture is kept, see below. A small copy is in `/data/previews`. | Until they are deleted, then in the trash |
| Trash: what was deleted, by whom and when. Its files are in `/library/.trash`. | Undo a mistake | 30 days, adjustable in Settings > Server, or until someone erases it |
| Copies of the database, in `/data/backups`. They hold everything this list says is in the database. | Undo an update that went wrong. Made only before an update that changes the database. | The last 3, for 30 days at most. What is deleted meanwhile, an account for example, stays in them until then |
| Daily copies of the database **with its key**, in `/data/backups/daily`. They hold everything this list says is in the database, and what it takes to read it | Get everything back after a mistake or a disk that dies. On by default, switched off in Settings > Backup | The last 7. What is deleted, an account for example, stays in them until 7 newer ones are made: a week, when Slicebook runs every day. Once the daily copy is switched off, those that are there go after 30 days, the ones made by hand included. The copies that you take elsewhere are yours to delete, those that an administrator downloads included: the activity log says who did |
| The last check of the library: its date, and which versions or photos were missing or damaged, without their names | Say it again when the page is opened | Until the next check |
| Files sent without a project: their name, their size, a fingerprint, the date, what the file says and its picture, in `/library/_waiting` and `/data/pictures` | Say later where they go. **Only who sent them sees them**, administrators do not. Whoever can read the disk of the server can open them, as every file | Until they are sorted, taken away, or the account is deleted |
| Files being sent, in `/data/uploads` | Survive a lost connection | Until they are complete, one day at most |
| Setup code, in `/data/setup-code` | Prove who owns a new instance | Until the first account is created |

A username typed wrongly at sign-in is not recorded: people sometimes type their password there.

Putting an older copy of the database back also brings back the accounts, the links and the prints that were deleted since. Delete them
again: nothing in the copy says that they were.

Addresses are also held in memory for a few minutes, to limit attempts and requests. So is the address where a
slicer fetches a file that someone opens in it: it gives that version alone, for 5 minutes, and leaves no
trace. The slicer gets the file as it was sent, with what it says about people.

A slicer can also send its files. Its token is written in its settings, on your computer, usually in clear: the one made for that only sends files,
and reads nothing. Nothing is kept about the slicer nor the computer.

What is in the heads of a printer is only held in memory while it prints. The number that the chip of a spool carries is never
asked. A Bambu Lab printer keeps no list of its prints: the last 25 that Slicebook saw are held in memory for **Fill in from the
printer**, and are gone when it stops.

The spools of the Filament page are asked from their manager each time, and not kept. For costs, they are asked at most
once a minute, while someone looks at a page that shows one, and only kept in memory. The card of a spool
links to its page there: members then see the address that an administrator gave, and only a click opens it.

### Photos

The browser draws each photo again before sending it, so its position, its date and the model of the
phone never leave the device. The server does it once more, for the photos that come through the API,
and writes the picture alone, under a neutral name. The original is not kept.

`_slicebook.json` and the notes written in the library contain the name of nobody, except the author of a model when someone wrote it in the
project.

### Public links

Nobody can create one until an administrator allows it in Settings > Server, on the server as in the interface. Once stopped there,
every link stops at the same moment, whoever made it.

Whoever has a link sees the project without an account. The page shows who runs the instance if an administrator wrote it, titles, the description, the author, the licence and the page of the
model when they were written, the good version of each file, and, unless its owner says otherwise, notes, links and photos. It never shows
accounts, dates, version comments, other versions, prints nor printers.

To show a large object, the page gets a light copy of it, which holds a shape and colours.

Files are given as copies without author, account identifier, dates, folders of a computer, names of
personal profiles, nor address or key of a printer: 3MF, G-code (text and binary), STEP, STL and OBJ. A photo that was sent among the
files, in JPEG, PNG or WebP, is given without the place where it was taken. Other formats are given
as they are, and the window that creates the link names them. The text of notes, names and
descriptions is shown as it was written: reread it before sharing.

### Export and deletion

In Settings > Account, each person can download everything the instance knows about them, and
delete their account.

The download is a JSON file. It holds the account, its sessions, tokens and links, the files without a project, the projects that it
belongs to, what the activity log says about it, and each thing that the person made: projects, files, versions, notes, photos, prints,
supplies, and what they put in the trash, with their words and the dates. Two things are left out. The words of a project that the
person does not see any more, since others may have written them. And the names and addresses of other people. The files
themselves come with the export of a project.

Someone whose account is disabled cannot sign in to do it: an administrator does it for them, with **Download their data** in **Manage**, in
Settings > People. The activity log says so. The names of the files that wait are not in that one, because administrators do not see them.

Deletion removes the account, its sessions, tokens and links, and the files that have no project yet. Entries of the
activity log lose the name, the address and the details, the one of the deletion included, and only say that something happened.
Projects stay, in the hands of the administrators: whoever does not want that deletes them first. The daily copies of the database keep
the account until newer ones take their place.

### What is removed from the files of a public link

| Format | Removed |
| --- | --- |
| 3MF, sliced or not | Account and author, copyright, dates, names of personal profiles and the whole profiles that come with the project, addresses and keys of printers, folders of a computer, notes of the slicer and of a printer, the drawing of a bed, pictures and documents that the project carries along, everything that Slicebook does not know, such as the profiles that Cura adds, properties of an office document. The position and the camera of photos used as textures |
| G-code, binary or not | Date, names of personal profiles, also in what the printer shows on its screen, the whole profile that Cura adds, the name that someone gave to the printer in Cura, addresses and keys of printers, folders of a computer, scripts, notes of the slicer and of a printer, wherever the slicer writes them |
| STEP | Name of the file, people, companies, addresses and dates |
| STL, OBJ | Every free text: comments, names of objects, material files |
| JPEG, PNG, WebP | Where and when the photo was taken, the camera, the author, every text. The picture and its colours stay as they are, and so does the side that is up |

When someone painted on an object in Cura, its project holds a picture of it, with a text that says which numbers stand for supports or for the seam.
That text stays, written again by Slicebook with nothing else in it: without it, the painted supports would be lost.

What you wrote yourself in a G-code stays, such as the message of a pause, or a comment of your start G-code. Read them again if your name may be there.

A file that has one of these names and turns out to be something else is not given at all, and neither is a binary G-code whose settings are packed in
a way that Slicebook does not read, nor one whose movements are and may name someone.

A SolidWorks or FreeCAD file often holds the name of its author and folders of their computer. Its page says so. Nothing can
be removed from it without damaging it: share an export instead.

A personal profile takes the name of the official one that it comes from, so that whoever gets the file knows where to start. When
the slicer does not tell, the name is emptied, unless it looks official: it says for which printer it is, after an `@`. A name of
your own that is written this way, and that comes from no other profile, stays. So does the name of a printer that you use as
its model. The page of a link does not show the settings of a print.

Comparing two versions reads all their settings, in both files, when someone asks. Nothing of it is kept.

## Stored in the browser

| Data | Key | Why | Kept |
| --- | --- | --- | --- |
| Session | Cookie `slicebook_session` | Recognise who is signed in. Out of reach of scripts, never sent to another site. | Until Slicebook is closed. With **Stay signed in**, 30 days after the last visit |
| Open pages | `slicebook.open` | Sign out when the last one is closed, without **Stay signed in**. Random numbers and times, never sent to the server. | Until the browser data is cleared |
| Theme | `slicebook.theme` | Remember the choice. Never sent to the server. | Until changed back to automatic |
| Scale of the library | `slicebook.scale` | Remember the choice. Never sent to the server. | Until the browser data is cleared |
| Order of the projects | `slicebook.order` | Remember the choice. Never sent to the server. | Until the browser data is cleared |
| Files that this browser could not draw | `slicebook.undrawable` | Not offer them at every visit. Identifiers without names, 200 at most, never sent to the server. | Until the browser data is cleared |
| Files that are being drawn | `slicebook.drawing` | Not draw again by itself a file that closed the page for want of memory. Identifiers without names, 20 at most, never sent to the server. | Until the file is drawn, or the page is closed |
| Language | `slicebook.locale` | Remember the choice. Never sent to the server. | Until the browser data is cleared |
| Format of the labels | `slicebook.label` | Remember the choice. Never sent to the server. | Until the browser data is cleared |
| Slicers of this computer | `slicebook.slicers` | Open files in them. Never sent to the server. | Until none is chosen |

Over HTTPS, the browser also keeps the page that says **Offline**: its scripts, its styles, its fonts and its texts, about half a
megabyte. **No project, no picture and no name is in it**, and nothing of the library is ever kept to be shown later. It goes away
with the browser data.

A file that a phone shares with the installed application goes to your server. The browser holds it in memory until the home page
is open, two minutes at most, and writes nothing on the device. A page that is not the installed application takes none.

The cookie is only set by signing in. The public pages under `/s/` store nothing at all.

## Logs

The same lines go to the output of the container and to `/data/logs`, which administrators read in Settings > Logs.
The container keeps its own up to 10 MB with the `compose.yaml` of Slicebook, and until it is replaced by an update.

- **Requests**: method, path, status, duration, and why one was refused. Those that only read something are left
  out, unless an administrator chooses **Detailed**. Client addresses, query strings, usernames, file names and browser
  names are never there. A share link appears as `/s/[token]`, and so does the address given to a slicer. The secret of a
  one-time link comes after a `#`, which browsers never send: it appears in no log, not even those of a proxy.
- **Errors**: their kind, their code, and the places of the program that they went through. Their message is left
  out, because it often holds the name of a file.
- **Errors of the pages**, which the browser of someone who is signed in sends to its own server and to nobody else:
  the same, and the kind of page, such as `/projects/:id`. What a message quotes and addresses are taken out. Public
  pages send nothing.

Nothing is sent to anyone: **Export** shows the text, and you decide what to do with it. It starts with the versions of
Slicebook and of the system, the user it runs as, the free room and the names of the integrations that are switched on.

The setup code is the only secret ever written in the output of the container, and it is not in Settings > Logs. It is worth
nothing once the first account exists.

A proxy in front of Slicebook has its own logs, which usually do contain addresses and full share
links.

## Sent elsewhere

Nothing by default. The interface and the public pages load no font, script or image from another
site. The QR codes of two-step sign-in, of labels and of build sheets are drawn by the browser. Those on paper hold the address of your Slicebook and
identifiers without names: whoever reads one without an account only sees the page to sign in. The words next to it are for everyone who holds the paper.

An integration talks to one address, the one that an administrator typed, once it is switched on in
Settings > Integrations:

| Integration | What it sends | When |
| --- | --- | --- |
| Spoolman | Questions about its spools and its catalogue of filaments, with nothing of yours in them. It is never changed | When spools or their prices are shown, when a print is written down, and after an update, to complete the spools of older prints. The catalogue once a day at most |
| Cost | Nothing: it is worked out by the server | |
| Printers (Moonraker) | Questions about what the printer is doing, what is in its heads, its last jobs and, when one has the size of a known file, its content. Never a command | Every 5 seconds to every minute, and when someone fills a print in from the printer |
| Printers (Bambu Lab) | Its access code, one message that asks for its state, and requests to read three things: the list of its notes about prints, the one of the print under way, and the start of the file that it prints. Never a command. Its serial number is read, and not kept | The state each time that the connection opens, the files when a print starts. In between, the printer says by itself what changes |

The server asks, not the browser: neither Spoolman nor a printer has to be open to the Internet.

Once an administrator has said yes, the server also asks `api.github.com` for the last version of Slicebook
and its changelog, once a day and at every start. GitHub sees the IP address of the connection and the
name `Slicebook`, and nothing else: neither the version in use nor anything of the instance. The home page
asks the question once, and Settings > Server changes the answer.

Public pages never show costs, selling prices, spools nor prints, and never make an integration speak.

The buttons of **About**, in the settings, lead to GitHub and Ko-fi. Nothing is asked from them until someone clicks, and the browser does
not tell them where the click came from.
