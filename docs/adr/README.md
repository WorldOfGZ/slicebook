# Architecture decisions

One file per decision: the context, the choice, what follows from it, and what was set aside. A
decision that changes gets a new file that replaces the old one, which stays, marked
*Superseded*.

| ADR | Decision |
| --- | --- |
| [0001](0001-fastapi-backend.md) | FastAPI backend in Python |
| [0002](0002-vue-frontend.md) | Vue 3 frontend with TypeScript and Vite |
| [0003](0003-local-sqlite.md) | SQLite on a local disk |
| [0004](0004-readable-library.md) | File library readable without the application |
| [0005](0005-built-in-integrations.md) | Built-in integrations, switched on in the interface |
| [0006](0006-api-first.md) | The interface only uses the public API |
| [0007](0007-sessions-and-tokens.md) | Session cookie for the interface, scoped tokens for scripts |
| [0008](0008-public-routes-under-s.md) | Public pages confined to `/s/` |
| [0009](0009-settings-in-the-interface.md) | Settings live in the database, no `.env` |
| [0010](0010-immutable-versions.md) | File versions are immutable and numbered |
| [0011](0011-privacy-by-design.md) | Privacy by Design |
| [0012](0012-optional-print-journal.md) | The print journal is optional and never automatic |
| [0013](0013-accounts-without-email.md) | Accounts without an e-mail address |
| [0014](0014-uploads-in-pieces.md) | Files arrive in pieces, and join the library whole |
| [0015](0015-trash.md) | Deleted items wait in a trash |
| [0016](0016-browser-draws.md) | Browsers draw objects, the server reads what slicers write |
| [0017](0017-public-links.md) | Public links give cleaned copies, and one answer when they fail |
| [0018](0018-import-and-export.md) | Folders come in and go out as folders |
| [0019](0019-light-copies.md) | Large objects are shown from light copies |
| [0020](0020-integration-contract.md) | Integrations answer questions, and never decide |
| [0021](0021-printers-are-read.md) | Printers are read by the server, and never commanded |
| [0022](0022-files-for-slicers.md) | A slicer fetches a file at an address that lasts a few minutes |
| [0023](0023-new-versions.md) | New versions are asked of GitHub, after a yes |
| [0024](0024-logs-to-show.md) | The logs are made to be shown |
| [0025](0025-cost-and-sale.md) | What a print costs is not what it sells for |
| [0026](0026-prices-of-each-printer.md) | The prices of a printer are kept with it |
| [0027](0027-prices-by-material.md) | A filament costs what its spool does |
| [0028](0028-spools-are-read.md) | Spools are read, and never written |
| [0029](0029-jobs-nobody-knows.md) | People say where a job comes from, when its name does not |
| [0030](0030-settings-of-prints.md) | The settings of a print are read, compared, and shared without names |
| [0031](0031-spools-of-a-print.md) | The printer says what it had loaded, before the file does |
| [0032](0032-the-good-version.md) | The good version is chosen, and never guessed |
| [0033](0033-offline-says-so.md) | Offline, Slicebook says so and shows nothing old |
| [0034](0034-files-that-wait.md) | A file can wait for its project |
| [0035](0035-a-complete-object.md) | A complete object is counted from its files |
| [0036](0036-old-notes.md) | A note keeps what it said before |
| [0037](0037-copies-and-checks.md) | The database is copied every day, and the library checked on demand |
| [0038](0038-what-failed-on-a-plate.md) | A plate says what failed on it, and the prints what an object came to |
| [0039](0039-several-objects-at-once.md) | One print can make several objects |
| [0040](0040-a-complete-object-without-a-cost.md) | A complete object needs neither a cost nor a sliced file for each part |
| [0041](0041-one-plate-for-two-printers.md) | One plate sliced for two printers counts once |
| [0042](0042-a-bambu-lab-printer.md) | A Bambu Lab printer is asked for its state, and recognised by its pictures |
| [0043](0043-what-a-filament-looks-like.md) | A filament is drawn with all its colours |
| [0044](0044-files-from-a-slicer.md) | A slicer sends files as it would to OctoPrint |
| [0045](0045-what-to-print-next.md) | What to print next is a list, and not a queue |
| [0046](0046-labels.md) | A label is printed by the browser, and says nothing in its code |
| [0047](0047-an-administrator-allows-sharing.md) | An administrator allows public links, once for the instance |
| [0048](0048-one-list-of-supplies.md) | What is bought is one list for all projects |
