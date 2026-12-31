# Architecture decisions

One file per decision: the context, the choice, what follows from it, and what was set aside.

**A decision says why something was chosen on a day, and not how Slicebook works today.** Its text stays as it was written. What changed since is in the
line under its title, and in the third column here. To know how something works, read the page of the last column, then the code, which
[Where things are](../dev/map.md) leads to.

A decision that changes gets a new file that replaces the old one, which stays, marked *Superseded*. One that adds to another says "Completes", and the other one then
says "Completed by".

| ADR | Decision | Changed or completed by | How it works today |
| --- | --- | --- | --- |
| [0001](0001-fastapi-backend.md) | FastAPI backend in Python | [0016](0016-browser-draws.md), [0021](0021-printers-are-read.md) | [How a request goes](../dev/map.md#how-a-request-goes) |
| [0002](0002-vue-frontend.md) | Vue 3 frontend with TypeScript and Vite | | [How a request goes](../dev/map.md#how-a-request-goes) |
| [0003](0003-local-sqlite.md) | SQLite on a local disk | [0037](0037-copies-and-checks.md) | [What is where](../install.md#what-is-where) |
| [0004](0004-readable-library.md) | File library readable without the application | | [Library](../library.md) |
| [0005](0005-built-in-integrations.md) | Built-in integrations, switched on in the interface | | [Integrations](../integrations.md) |
| [0006](0006-api-first.md) | The interface only uses the public API | | [API](../api.md) |
| [0007](0007-sessions-and-tokens.md) | Session cookie for the interface, scoped tokens for scripts | [0051](0051-rights-are-checked-again.md) | [Stay signed in](../accounts.md#stay-signed-in), [Get a token](../api.md#get-a-token) |
| [0008](0008-public-routes-under-s.md) | Public pages confined to `/s/` | | [Your own sign-in in front](../proxy.md#your-own-sign-in-in-front) |
| [0009](0009-settings-in-the-interface.md) | Settings live in the database, no `.env` | [0037](0037-copies-and-checks.md) | [Settings](../reference.md) |
| [0010](0010-immutable-versions.md) | File versions are immutable and numbered | [0032](0032-the-good-version.md), [0037](0037-copies-and-checks.md) | [Versions](../projects.md#versions) |
| [0011](0011-privacy-by-design.md) | Privacy by Design | [0030](0030-settings-of-prints.md), [0047](0047-an-administrator-allows-sharing.md), [0056](0056-binary-movements.md) | [Privacy](../PRIVACY.md) |
| [0012](0012-optional-print-journal.md) | The print journal is optional and never automatic | [0029](0029-jobs-nobody-knows.md), [0045](0045-what-to-print-next.md) | [Prints](../printing.md) |
| [0013](0013-accounts-without-email.md) | Accounts without an e-mail address | | [Accounts](../accounts.md) |
| [0014](0014-uploads-in-pieces.md) | Files arrive in pieces, and join the library whole | | [Files](../projects.md#files) |
| [0015](0015-trash.md) | Deleted items wait in a trash | | [The trash](../projects.md#the-trash) |
| [0016](0016-browser-draws.md) | Browsers draw objects, the server reads what slicers write | [0055](0055-files-that-say-less.md) | [Files](../projects.md#files), [File formats](../reference.md#file-formats) |
| [0017](0017-public-links.md) | Public links give cleaned copies, and one answer when they fail | [0047](0047-an-administrator-allows-sharing.md), [0051](0051-rights-are-checked-again.md) | [Sharing](../sharing.md) |
| [0018](0018-import-and-export.md) | Folders come in and go out as folders | | [Import folders](../library.md#import-folders) |
| [0019](0019-light-copies.md) | Large objects are shown from light copies | | [Troubleshooting](../troubleshooting.md#objects) |
| [0020](0020-integration-contract.md) | Integrations answer questions, and never decide | [0028](0028-spools-are-read.md) | [Write an integration](../dev/integrations.md) |
| [0021](0021-printers-are-read.md) | Printers are read by the server, and never commanded | [0029](0029-jobs-nobody-knows.md), [0031](0031-spools-of-a-print.md), [0038](0038-what-failed-on-a-plate.md), [0042](0042-a-bambu-lab-printer.md), [0050](0050-what-comes-from-outside-is-bounded.md) | [Printers](../printing.md#printers) |
| [0022](0022-files-for-slicers.md) | A slicer fetches a file at an address that lasts a few minutes | | [Open in a slicer](../projects.md#open-in-a-slicer) |
| [0023](0023-new-versions.md) | New versions are asked of GitHub, after a yes | | [Know about new versions](../update.md#know-about-new-versions) |
| [0024](0024-logs-to-show.md) | The logs are made to be shown | | [Troubleshooting](../troubleshooting.md), [Lines of the logs](../messages.md#lines-of-the-logs) |
| [0025](0025-cost-and-sale.md) | What a print costs is not what it sells for | [0035](0035-a-complete-object.md), [0038](0038-what-failed-on-a-plate.md) | [Cost](../integrations.md#cost) |
| [0026](0026-prices-of-each-printer.md) | The prices of a printer are kept with it | | [What each printer costs](../integrations.md#what-each-printer-costs) |
| [0027](0027-prices-by-material.md) | A filament costs what its spool does | | [What each filament costs](../integrations.md#what-each-filament-costs) |
| [0028](0028-spools-are-read.md) | Spools are read, and never written | [0031](0031-spools-of-a-print.md), [0042](0042-a-bambu-lab-printer.md), [0043](0043-what-a-filament-looks-like.md) | [Filament](../printing.md#filament) |
| [0029](0029-jobs-nobody-knows.md) | People say where a job comes from, when its name does not | [0052](0052-nothing-crosses-from-one-project-to-another.md) | [Printers](../printing.md#printers) |
| [0030](0030-settings-of-prints.md) | The settings of a print are read, compared, and shared without names | [0053](0053-done-by-hand.md) | [Print settings](../projects.md#print-settings) |
| [0031](0031-spools-of-a-print.md) | The printer says what it had loaded, before the file does | | [Filament](../printing.md#filament) |
| [0032](0032-the-good-version.md) | The good version is chosen, and never guessed | | [Versions](../projects.md#versions) |
| [0033](0033-offline-says-so.md) | Offline, Slicebook says so and shows nothing old | | [When Slicebook cannot be reached](../projects.md#when-slicebook-cannot-be-reached) |
| [0034](0034-files-that-wait.md) | A file can wait for its project | [0052](0052-nothing-crosses-from-one-project-to-another.md) | [Files without a project](../projects.md#files-without-a-project) |
| [0035](0035-a-complete-object.md) | A complete object is counted from its files | [0038](0038-what-failed-on-a-plate.md), [0039](0039-several-objects-at-once.md), [0041](0041-one-plate-for-two-printers.md), [0048](0048-one-list-of-supplies.md) | [The parts list](../projects.md#the-parts-list) |
| [0036](0036-old-notes.md) | A note keeps what it said before | | [Notes](../projects.md#notes-photos-and-links) |
| [0037](0037-copies-and-checks.md) | The database is copied every day, and the library checked on demand | [0051](0051-rights-are-checked-again.md), [0052](0052-nothing-crosses-from-one-project-to-another.md), [0055](0055-files-that-say-less.md), [0057](0057-a-copy-in-the-browser.md) | [Back up](../backup.md) |
| [0038](0038-what-failed-on-a-plate.md) | A plate says what failed on it, and the prints what an object came to | [0039](0039-several-objects-at-once.md), [0040](0040-a-complete-object-without-a-cost.md), [0041](0041-one-plate-for-two-printers.md), [0056](0056-binary-movements.md) | [When a part of the plate failed](../printing.md#when-a-part-of-the-plate-failed) |
| [0039](0039-several-objects-at-once.md) | One print can make several objects | | [The parts list](../projects.md#the-parts-list) |
| [0040](0040-a-complete-object-without-a-cost.md) | A complete object needs neither a cost nor a sliced file for each part | | [The parts list](../projects.md#the-parts-list) |
| [0041](0041-one-plate-for-two-printers.md) | One plate sliced for two printers counts once | | [The parts list](../projects.md#the-parts-list) |
| [0042](0042-a-bambu-lab-printer.md) | A Bambu Lab printer is asked for its state, and recognised by its pictures | [0050](0050-what-comes-from-outside-is-bounded.md) | [Bambu Lab](../integrations.md#bambu-lab) |
| [0043](0043-what-a-filament-looks-like.md) | A filament is drawn with all its colours | | [Colours and finishes](../integrations.md#colours-and-finishes) |
| [0044](0044-files-from-a-slicer.md) | A slicer sends files as it would to OctoPrint | [0050](0050-what-comes-from-outside-is-bounded.md) | [Send from a slicer](../projects.md#send-from-a-slicer) |
| [0045](0045-what-to-print-next.md) | What to print next is a list, and not a queue | | [What to print next](../printing.md#what-to-print-next) |
| [0046](0046-labels.md) | A label is printed by the browser, and says nothing in its code | | [A label](../printing.md#a-label-on-a-box-or-an-object) |
| [0047](0047-an-administrator-allows-sharing.md) | An administrator allows public links, once for the instance | | [Sharing](../sharing.md) |
| [0048](0048-one-list-of-supplies.md) | What is bought is one list for all projects | [0052](0052-nothing-crosses-from-one-project-to-another.md) | [Supplies](../projects.md#supplies) |
| [0049](0049-a-sheet-to-build-from.md) | A sheet holds what is ticked, and never who ticked it | | [The build sheet](../projects.md#the-build-sheet) |
| [0050](0050-what-comes-from-outside-is-bounded.md) | What comes from outside has a size, a duration and a range | | [Limits](../reference.md#limits) |
| [0051](0051-rights-are-checked-again.md) | A right is checked again when its turn comes | [0057](0057-a-copy-in-the-browser.md) | [Security](../../SECURITY.md) |
| [0052](0052-nothing-crosses-from-one-project-to-another.md) | Nothing goes from one project to another without a word | | [Files without a project](../projects.md#files-without-a-project) |
| [0053](0053-done-by-hand.md) | What is done by hand on an object is told, and never shown as printed when it is not | [0054](0054-files-of-cura.md), [0056](0056-binary-movements.md) | [Print settings](../projects.md#print-settings) |
| [0054](0054-files-of-cura.md) | The settings of Cura are worked out, and what its G-code leaves out stays unknown | | [Files of Cura](../projects.md#files-of-cura) |
| [0055](0055-files-that-say-less.md) | A file that says less after an update is reported | | [After an update](../update.md#after-an-update) |
| [0056](0056-binary-movements.md) | The movements of a binary G-code are read, and packed again when they name someone | | [Print settings](../projects.md#print-settings) |
| [0057](0057-a-copy-in-the-browser.md) | A copy of the database can be downloaded, with the password typed again | | [Take a copy with your browser](../backup.md#take-a-copy-with-your-browser) |
