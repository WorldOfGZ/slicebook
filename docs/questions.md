# Questions

Short answers, and where to read more. What does not work is in [Troubleshooting](troubleshooting.md), and every message in
[Messages](messages.md).

- [Before you install it](#before-you-install-it)
- [Files and projects](#files-and-projects)
- [Slicers](#slicers)
- [Printers and prints](#printers-and-prints)
- [Filament and costs](#filament-and-costs)
- [Sharing and accounts](#sharing-and-accounts)
- [Running it](#running-it)
- [What Slicebook does not do](#what-slicebook-does-not-do)

## Before you install it

### What is it for?

Keeping a 3D printing project in one place, from its files to the day you make it again: every version, the parts to print, what is to buy, what it
costs, what is done and what is left. Printers, spools, costs and the print journal are optional.

### What does it need?

Docker, on a 64-bit machine: a PC, a server, a NAS or a Raspberry Pi. [Install](install.md) says how.

### Does it need the Internet?

No, once it is installed. It calls nobody by itself, and only asks GitHub for new versions if an administrator said yes. See
[Network](reference.md#network).

### Does it work over plain HTTP?

Yes, at home. You need [HTTPS](proxy.md) before you open it to the Internet, to install it as an application, and to send links to people elsewhere.

### Is it free?

Yes, under the AGPL-3.0: use it, change it and share it, with its source code.

### Is it finished?

Not yet. Versions start with 0 until it has been used enough to be called stable: the [roadmap](../ROADMAP.md) says when. Keep a
[backup](backup.md).

### In which languages?

English and French. **Settings > Account** has the choice.

## Files and projects

### Which files can I keep?

Any file. [File formats](reference.md#file-formats) says which ones are drawn, read, compared and cleaned.

### Why does my file not show in three dimensions?

Browsers draw STL, OBJ and 3MF. Add one of them next to the source. A G-code holds movements and not a shape: its page shows the pictures that
the slicer put in it.

### Can Slicebook use my folders where they are?

No, it has its own tree. It [imports your folders](library.md#import-folders), as copies, and leaves the originals alone unless you ask to erase them.

### Can I open the library with the explorer of my computer?

Yes, to look and to copy. Do not rename or move anything there: Slicebook knows its files by their place.
[Library](library.md) shows how it is made.

### Where are the originals of my versions?

In `library`, in the folder of the project, then of the file: `v001_arm.stl`, `v002_arm.stl`. They are what you sent, byte for byte.

### How do I replace a file?

You do not: [add a version](projects.md#versions). The old one stays, and you can compare them.

### I sent a version by mistake

In the menu of the file, **Delete this version**. It goes to the trash, and the others keep their number.

### Can I print an older version than the last one?

Yes. Tick **The good version** on it: it becomes the one that opens first, that is shared and that is printed.

### Can I move a file to another project?

Not in one step. Download it, add it to the other project, then delete the first one. Its older versions, its comments and its prints stay with
the first project.

### Can I copy a whole project?

[Export it](library.md#export-a-project), unpack the archive into `library/_import`, then import it. You get another project with the same history.

### Can I take a model from a site with its address?

No. Slicebook never visits a site. Download the file, add it, then write the page in [Author and licence](projects.md#author-and-licence) or in
**Links**.

### A project has disappeared from the list

The list leaves archived projects out: choose **Archived** in the list of statuses, under its title. Otherwise look in the **Trash**, or ask its owner whether you still
have access.

### How do I get back what I deleted?

**Trash**, in the menu of the project, or in the menu of the list for a whole project. For 30 days, or the time that an administrator chose.

### The disk is full

**Largest first** puts the largest projects on top. [What a project takes](projects.md#what-a-project-takes) says what they are made of. Delete the versions
that you do not need any more, then empty the trash.

## Slicers

### Which slicers can open a file from Slicebook?

Snapmaker Orca, OrcaSlicer, Bambu Studio, Cura, ElegooSlicer and QIDI Studio, from a computer. [Open in a slicer](projects.md#open-in-a-slicer).

### Why not PrusaSlicer?

It only accepts files from Printables and Thingiverse. Use **Download**, then open the file.

### Which slicers can send a file to Slicebook?

OrcaSlicer and PrusaSlicer, Bambu Studio and Snapmaker Orca with some printers. [Send from a slicer](projects.md#send-from-a-slicer).

### Why is Upload and Print refused?

Slicebook never starts a print. Choose **Upload** in the slicer.

### Nothing opens when I click

The slicer must be installed on this computer, and chosen in **My slicers**, in **Settings > Account**. The browser may also ask once whether it may open
that program.

### Why are the settings of my print not shown?

They are read in the files of OrcaSlicer, Bambu Studio, Snapmaker Orca, PrusaSlicer, Cura and those made from them. A G-code of Cura only holds the
settings that were changed from the profile: send its project to have all of them. See [Files of Cura](projects.md#files-of-cura).

## Printers and prints

### Which printers work with it?

Those that run Klipper, through Moonraker, and those of Bambu Lab. [Integrations](integrations.md#printers) says what was tried. Without a link, you can still
write down the prints of any printer by hand.

### Can Slicebook start, pause or stop a print?

No, and it stays that way: it only reads. The list **To print** is a reminder, and not a queue.

### Are my prints recorded by themselves?

No. When a print of a project ends, the home page offers to write it down. Without an answer, nothing is kept.

### Does a Bambu Lab printer need the cloud or LAN mode?

None of them. It needs its address and its access code. [How to link it](integrations.md#bambu-lab).

### Slicebook does not recognise what my printer prints

It looks for the same file, then for the same picture of the plate, then for the name. Keep in Slicebook the file that you print: the G-code, or the 3MF saved
after you placed the objects. A name that says nothing, such as `cube`, `part` or `test`, is not enough. **Choose its project**, on the home page, tells it.

### Can I write down a print that I made last month?

Yes. In **Details**, change the date, the time and the weight.

### Why is there no Prints or Filament in my menu?

**Prints** comes with the first print, or the first thing on the list **To print**. **Filament** comes with the first print too, or with
[Spoolman](integrations.md#spoolman). An administrator may also have switched the **Print journal** off.

## Filament and costs

### Does Slicebook manage spools?

It shows those of [Spoolman](integrations.md#spoolman). Without Spoolman, the prints still keep the material and the colour that their file says.

### Does it lower what is left in Spoolman?

No, it never changes anything there. A file knows nothing of a purge, nor of a filament that was cut. Weigh the spool, or let another tool do it.

### Does it read the spools of an AMS?

No. Prints are followed, and you choose the spools yourself.

### Why is there no cost?

An administrator switches [Cost](integrations.md#cost) on. Then only sliced files have one, because the others say neither a time nor a weight.

### Why is a cost higher than I expect?

**See the details** shows every amount. It is often **Preparation**, or the price of a spool that was given for another weight in Spoolman.
[What each filament costs](integrations.md#what-each-filament-costs).

### In which currency?

The one that you type in the settings of Cost, with its three letters. Amounts are never converted: prints in another currency are left out of the sums.

### Does it count my stock of screws?

No. [Supplies](projects.md#supplies) say what an item costs and which projects take it, and not how many are left.

## Sharing and accounts

### Does a visitor need an account?

No. Whoever has the [public link](sharing.md) opens it in a browser.

### Can I show an object without giving the file?

No. A visitor who sees an object has received its shape. The number of downloads is a courtesy.

### Can a public link be found by a search engine?

Pages ask them not to, and nothing leads to a link that you did not publish. Add a password if it matters.

### Who can see my projects?

The people that you add to each one, and the administrators, who see everything.

### Can two people change the same project?

Yes. Files never collide, since each one adds a version. When two people change the same note, the second one is told.

### I forgot my password, or lost my phone

[Forgotten password](accounts.md#forgotten-password) and [Lost phone](accounts.md#lost-phone). There is no e-mail: an administrator makes a link, or
a command on the server does.

### Can I use the accounts of Google, GitHub, LDAP or Authentik?

No, Slicebook has its own. You can put such a sign-in [in front of it](proxy.md#your-own-sign-in-in-front), and people then sign in twice.

### What does Slicebook know about me?

A username, and what you put in it. [Privacy](PRIVACY.md) lists every piece of data, and **My data**, in **Settings > Account**, gives you yours.

## Running it

### What do I have to back up?

The folders `library` and `data/backups/daily`. [Back up](backup.md) explains why these two, and how to get everything back.

### How do I move it to another machine?

As you would [get it back on a new one](backup.md#on-a-new-one).

### How do I move the library to another disk?

Stop Slicebook, copy the whole `library` folder, change the left side of `./library:/library` in `compose.yaml`, then `docker compose up -d`. The files must keep
the same names.

### Does it update by itself?

No. It can tell you that a version is out. [Update](update.md) is one command.

### Can I go back to the version before?

Yes, with the copy of the database that was made before the update: [Go back](update.md#go-back).

### Can it live in a folder of my site, such as `example.com/prints`?

No, it needs [a name of its own](proxy.md), such as `prints.example.com`.

### Can the database be on my NAS?

Only if Slicebook runs on the NAS itself. The database must be on a local disk. [The library](install.md#files-on-a-nas) can be on a share.

### Can I use PostgreSQL or MySQL?

No. SQLite is part of Slicebook, and there is nothing to install.

### Can I run two containers on the same folders?

No. One database and one library belong to one Slicebook.

### Where are the settings in `compose.yaml`?

There are none, besides [what the container needs](reference.md#composeyaml). Everything else is in the interface.

### Can a script do what I do?

Yes, all of the interface goes through the [API](api.md).

### Where do I ask something that is not here?

In the [discussions](https://github.com/WorldOfGZ/slicebook/discussions/new?category=q-a). For something that does not work, or an idea, open an
[issue](https://github.com/WorldOfGZ/slicebook/issues/new/choose).

## What Slicebook does not do

So that you do not look for it. Some of it is a choice, and the page says why.

| It does not | Why, or what to do instead |
| --- | --- |
| Send anything to a printer, or start a print | [Printers are only read](adr/0021-printers-are-read.md) |
| Record prints by itself | [The journal is written by people](adr/0012-optional-print-journal.md) |
| Change anything in Spoolman | [Spools are only read](adr/0028-spools-are-read.md) |
| Slice, convert or repair files | Your slicer and your CAD program do |
| Show the movements of a G-code, layer by layer | Your slicer does |
| Draw STEP, Fusion or OpenSCAD files | Add an STL or a 3MF next to them |
| Read printers other than Klipper and Bambu Lab, such as OctoPrint or PrusaLink | Write their prints down by hand, or [write an integration](dev/integrations.md) |
| Follow a printer that is on another network | The server must reach it: a private network can link them |
| Take models from a site by their address | Download them first |
| Send e-mails or notifications | [There is no address to send them to](adr/0013-accounts-without-email.md) |
| Let strangers create an account | Accounts are [by invitation](accounts.md#invite-someone) |
| Let visitors write, comment or send files | Invite them instead |
| Use the accounts of another service | See [Sharing and accounts](#sharing-and-accounts) |
| Keep a stock of supplies | It keeps their price and their use |
| Show your projects without a connection | [It would show something out of date](adr/0033-offline-says-so.md) |
| Add plugins from elsewhere | [Integrations come with Slicebook](adr/0005-built-in-integrations.md) |
| Count its users, or send statistics | [Privacy by Design](adr/0011-privacy-by-design.md) |
