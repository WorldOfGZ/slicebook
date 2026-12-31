# Where things are

For whoever looks for the code behind something that the interface does. Each line goes from a subject to the page that explains it to users, then to
the code, then to the decision that says why it is so.

**When two of them disagree, the code is right**, then the page for users, then the changelog. A [decision](../adr/README.md) says why something was chosen on a day, and not
how it works today: some have been completed since.

## How a request goes

```
browser -> frontend/src (views, components) -> /api/v1 -> backend/slicebook/api/v1 (rights, shapes) -> services (rules) -> models, storage, integrations
```

- The [routes](../../backend/slicebook/api/v1/__init__.py) only check rights and shapes. The [services](../../backend/slicebook/services/) hold the rules, and are the only ones that write to the
  database.
- Every refusal is an [error code](../../backend/slicebook/core/errors.py). The interface translates it with the key `errors.<code>` of its
  [language files](../../frontend/src/locales/en.json). [Messages](../messages.md) lists them.
- To find the code behind a text of the interface, look for the text in [en.json](../../frontend/src/locales/en.json) or
  [fr.json](../../frontend/src/locales/fr.json), which have the same keys, then for its key in `frontend/src`.
- Files that strangers may have made are read by a [process of its own](../../backend/slicebook/services/isolated.py), which runs
  [metadata](../../backend/slicebook/metadata/__main__.py). What comes from outside has limits, wherever it comes in: [ADR 0050](../adr/0050-what-comes-from-outside-is-bounded.md).
- A right is read again once a request is alone with what it changes: [guard](../../backend/slicebook/services/guard.py) for accounts,
  [rights](../../backend/slicebook/services/rights.py) for projects ([ADR 0051](../adr/0051-rights-are-checked-again.md)).

## By subject

### Projects and files

| Subject | For users | Interface | Server | Why |
| --- | --- | --- | --- | --- |
| List of projects | [Find a project](../projects.md#find-a-project) | [LibraryView](../../frontend/src/views/LibraryView.vue) | [projects](../../backend/slicebook/services/projects.py), [sizes](../../backend/slicebook/services/sizes.py) | |
| Search | [Find a project](../projects.md#find-a-project) | [SearchBox](../../frontend/src/components/SearchBox.vue) | [search](../../backend/slicebook/services/search.py) | |
| Sending files | [Files](../projects.md#files) | [UploadDialog](../../frontend/src/views/project/UploadDialog.vue), [upload](../../frontend/src/api/upload.ts) | [uploads](../../backend/slicebook/services/uploads.py), [files](../../backend/slicebook/services/files.py) | [0014](../adr/0014-uploads-in-pieces.md) |
| Formats and their check | [File formats](../reference.md#file-formats) | [read](../../frontend/src/three/read.ts) | [kinds](../../backend/slicebook/storage/kinds.py) | |
| Versions, the good one | [Versions](../projects.md#versions) | [VersionBand](../../frontend/src/views/project/VersionBand.vue) | [files](../../backend/slicebook/services/files.py) | [0010](../adr/0010-immutable-versions.md), [0032](../adr/0032-the-good-version.md) |
| Files without a project | [Files without a project](../projects.md#files-without-a-project) | [SortSection](../../frontend/src/views/home/SortSection.vue) | [waiting](../../backend/slicebook/services/waiting.py) | [0034](../adr/0034-files-that-wait.md) |
| Notes | [Notes](../projects.md#notes-photos-and-links) | [NotesSection](../../frontend/src/views/project/NotesSection.vue) | [notes](../../backend/slicebook/services/notes.py) | [0036](../adr/0036-old-notes.md) |
| Photos | [Photos](../projects.md#notes-photos-and-links) | [photo](../../frontend/src/photo.ts) | [photos](../../backend/slicebook/services/photos.py) | [0011](../adr/0011-privacy-by-design.md) |
| Supplies | [Supplies](../projects.md#supplies) | [ArticlesPanel](../../frontend/src/views/articles/ArticlesPanel.vue), [SupplyList](../../frontend/src/views/project/SupplyList.vue) | [articles](../../backend/slicebook/services/articles.py), [hardware](../../backend/slicebook/services/hardware.py) | [0048](../adr/0048-one-list-of-supplies.md) |
| Parts list, complete object | [The parts list](../projects.md#the-parts-list) | [CompleteSection](../../frontend/src/views/project/CompleteSection.vue) | [made](../../backend/slicebook/services/made.py), [costs](../../backend/slicebook/services/costs.py) | [0035](../adr/0035-a-complete-object.md), [0039](../adr/0039-several-objects-at-once.md), [0041](../adr/0041-one-plate-for-two-printers.md) |
| Build sheet | [The build sheet](../projects.md#the-build-sheet) | [SheetView](../../frontend/src/views/project/SheetView.vue), [SheetPaper](../../frontend/src/views/project/SheetPaper.vue), [sheet](../../frontend/src/views/project/sheet.ts) | [sheets](../../backend/slicebook/services/sheets.py) | [0049](../adr/0049-a-sheet-to-build-from.md) |
| Author and licence | [Author and licence](../projects.md#author-and-licence) | [CreditFields](../../frontend/src/views/project/CreditFields.vue) | [credits](../../backend/slicebook/services/credits.py) | |
| People of a project | [Work with others](../projects.md#work-with-others) | [MembersDialog](../../frontend/src/views/project/MembersDialog.vue) | [rights](../../backend/slicebook/services/rights.py) | |
| Trash | [The trash](../projects.md#the-trash) | [TrashView](../../frontend/src/views/TrashView.vue) | [trash](../../backend/slicebook/services/trash.py) | [0015](../adr/0015-trash.md) |
| Files on the disk | [Library](../library.md) | | [library](../../backend/slicebook/storage/library.py), [names](../../backend/slicebook/storage/names.py), [changes](../../backend/slicebook/services/changes.py) | [0004](../adr/0004-readable-library.md) |
| Import and export | [Import folders](../library.md#import-folders) | [ImportPage](../../frontend/src/views/settings/ImportPage.vue) | [imports](../../backend/slicebook/services/imports.py), [archives](../../backend/slicebook/services/archives.py) | [0018](../adr/0018-import-and-export.md) |

### Objects and slicers

| Subject | For users | Interface | Server | Why |
| --- | --- | --- | --- | --- |
| Drawing an object | [Files](../projects.md#files) | [ObjectViewer](../../frontend/src/components/ObjectViewer.vue), [stage](../../frontend/src/three/stage.ts) | | [0016](../adr/0016-browser-draws.md) |
| Comparing two versions | [Versions](../projects.md#versions) | [compare](../../frontend/src/three/compare.ts) | [comparison](../../backend/slicebook/services/comparison.py), for the settings | [0016](../adr/0016-browser-draws.md) |
| Light copies | [Troubleshooting](../troubleshooting.md#objects) | [lighten](../../frontend/src/three/lighten.ts) | [light](../../backend/slicebook/metadata/light.py) | [0019](../adr/0019-light-copies.md) |
| Missing pictures | [Draw the missing pictures](../projects.md#draw-the-missing-pictures) | [MissingPictures](../../frontend/src/views/MissingPictures.vue) | [projects](../../backend/slicebook/services/projects.py) | |
| What a sliced file says | [Files](../projects.md#files) | [VersionDetails](../../frontend/src/views/project/VersionDetails.vue) | [analysis](../../backend/slicebook/services/analysis.py), [gcode](../../backend/slicebook/metadata/gcode.py), [threemf](../../backend/slicebook/metadata/threemf.py), [bgcode](../../backend/slicebook/metadata/bgcode.py), [packed](../../backend/slicebook/metadata/packed.py) | [0016](../adr/0016-browser-draws.md) |
| Settings of a print | [Print settings](../projects.md#print-settings) | [SlicingCard](../../frontend/src/views/project/SlicingCard.vue) | [slicing](../../backend/slicebook/metadata/slicing.py) | [0030](../adr/0030-settings-of-prints.md) |
| What was done by hand, and where a print stops | [Print settings](../projects.md#print-settings) | [slicing](../../frontend/src/views/project/slicing.ts) | [by_hand](../../backend/slicebook/metadata/by_hand.py), [painting](../../backend/slicebook/metadata/painting.py), [pieces](../../backend/slicebook/metadata/pieces.py) | [0053](../adr/0053-done-by-hand.md), [0056](../adr/0056-binary-movements.md) |
| Files of Cura | [Files of Cura](../projects.md#files-of-cura) | [slicing](../../frontend/src/views/project/slicing.ts) | [cura](../../backend/slicebook/metadata/cura.py), [cura_project](../../backend/slicebook/metadata/cura_project.py), [cura_painting](../../backend/slicebook/metadata/cura_painting.py), [formulas](../../backend/slicebook/metadata/formulas.py), [ufp](../../backend/slicebook/metadata/ufp.py) | [0054](../adr/0054-files-of-cura.md) |
| Open in a slicer | [Open in a slicer](../projects.md#open-in-a-slicer) | [slicers](../../frontend/src/slicers.ts) | [handovers](../../backend/slicebook/services/handovers.py) | [0022](../adr/0022-files-for-slicers.md) |
| Send from a slicer | [Send from a slicer](../projects.md#send-from-a-slicer) | [SlicerSetup](../../frontend/src/components/SlicerSetup.vue) | [sending](../../backend/slicebook/api/sending.py) | [0044](../adr/0044-files-from-a-slicer.md) |

### Prints, printers, filament and costs

| Subject | For users | Interface | Server | Why |
| --- | --- | --- | --- | --- |
| Print journal | [Write a print down](../printing.md#write-a-print-down) | [PrintDialog](../../frontend/src/views/project/PrintDialog.vue) | [prints](../../backend/slicebook/services/prints.py) | [0012](../adr/0012-optional-print-journal.md) |
| What failed on a plate | [When a part of the plate failed](../printing.md#when-a-part-of-the-plate-failed) | [WhatFailed](../../frontend/src/views/project/WhatFailed.vue) | [made](../../backend/slicebook/services/made.py) | [0038](../adr/0038-what-failed-on-a-plate.md) |
| The tries before a good print | [From the first try to the good one](../printing.md#from-the-first-try-to-the-good-one) | [tries](../../frontend/src/views/project/tries.ts), [TriesDialog](../../frontend/src/views/project/TriesDialog.vue) | [comparison](../../backend/slicebook/services/comparison.py) | |
| Print again | [Print again](../printing.md#print-again) | [ReprintDialog](../../frontend/src/views/project/ReprintDialog.vue) | [worked](../../backend/slicebook/services/worked.py) | |
| Labels | [A label on a box or an object](../printing.md#a-label-on-a-box-or-an-object) | [label](../../frontend/src/label.ts) | | [0046](../adr/0046-labels.md) |
| What to print next | [What to print next](../printing.md#what-to-print-next) | [PlannedPrints](../../frontend/src/views/PlannedPrints.vue) | [planned](../../backend/slicebook/services/planned.py) | [0045](../adr/0045-what-to-print-next.md) |
| Following a printer | [Printers](../printing.md#printers) | [PrinterStrip](../../frontend/src/views/home/PrinterStrip.vue), [PrintersPage](../../frontend/src/views/settings/PrintersPage.vue) | [printers](../../backend/slicebook/services/printers.py) | [0021](../adr/0021-printers-are-read.md) |
| Recognising what is printed | [Printers](../printing.md#printers) | [ClaimDialog](../../frontend/src/views/home/ClaimDialog.vue) | [recognition](../../backend/slicebook/services/recognition.py) | [0029](../adr/0029-jobs-nobody-knows.md), [0042](../adr/0042-a-bambu-lab-printer.md) |
| Klipper | [Klipper](../integrations.md#klipper) | | [moonraker](../../backend/slicebook/integrations/moonraker/integration.py) | [0021](../adr/0021-printers-are-read.md) |
| Bambu Lab | [Bambu Lab](../integrations.md#bambu-lab) | | [bambulab](../../backend/slicebook/integrations/bambulab/integration.py) | [0042](../adr/0042-a-bambu-lab-printer.md) |
| Spools | [Filament](../printing.md#filament) | [FilamentView](../../frontend/src/views/filament/FilamentView.vue) | [spools](../../backend/slicebook/services/spools.py), [spoolman](../../backend/slicebook/integrations/spoolman/integration.py) | [0028](../adr/0028-spools-are-read.md), [0031](../adr/0031-spools-of-a-print.md), [0043](../adr/0043-what-a-filament-looks-like.md) |
| Statistics | [What you used](../printing.md#what-you-used) | [FilamentStatistics](../../frontend/src/views/filament/FilamentStatistics.vue) | [consumption](../../backend/slicebook/services/consumption.py) | |
| Costs | [Costs](../printing.md#costs), [Cost](../integrations.md#cost) | [CostDialog](../../frontend/src/components/CostDialog.vue) | [costs](../../backend/slicebook/services/costs.py), [cost](../../backend/slicebook/integrations/cost/integration.py), [materials](../../backend/slicebook/services/materials.py) | [0025](../adr/0025-cost-and-sale.md), [0026](../adr/0026-prices-of-each-printer.md), [0027](../adr/0027-prices-by-material.md) |
| Integrations | [Integrations](../integrations.md), [Write an integration](integrations.md) | [IntegrationsPage](../../frontend/src/views/settings/IntegrationsPage.vue) | [contract](../../backend/slicebook/integrations/contract.py), [integrations](../../backend/slicebook/services/integrations.py), [outgoing](../../backend/slicebook/integrations/outgoing.py) | [0005](../adr/0005-built-in-integrations.md), [0020](../adr/0020-integration-contract.md) |

### Sharing, accounts and the instance

| Subject | For users | Interface | Server | Why |
| --- | --- | --- | --- | --- |
| Public links | [Sharing](../sharing.md) | [ShareDialog](../../frontend/src/views/project/ShareDialog.vue) | [shares](../../backend/slicebook/services/shares.py) | [0017](../adr/0017-public-links.md), [0047](../adr/0047-an-administrator-allows-sharing.md) |
| The public page | [What visitors see](../sharing.md#what-visitors-see) | [ShareApp](../../frontend/share/ShareApp.vue) | [share](../../backend/slicebook/api/share.py) | [0008](../adr/0008-public-routes-under-s.md) |
| Cleaned copies | [What is removed](../PRIVACY.md#what-is-removed-from-the-files-of-a-public-link) | | [clean](../../backend/slicebook/metadata/clean.py) | [0011](../adr/0011-privacy-by-design.md) |
| Signing in, sessions | [Stay signed in](../accounts.md#stay-signed-in) | [SignInView](../../frontend/src/views/SignInView.vue) | [sessions](../../backend/slicebook/services/sessions.py), [limits](../../backend/slicebook/core/limits.py) | [0007](../adr/0007-sessions-and-tokens.md) |
| Two-step sign-in | [Two-step sign-in](../accounts.md#two-step-sign-in) | [TwoStepSetting](../../frontend/src/views/settings/TwoStepSetting.vue) | [two_step](../../backend/slicebook/services/two_step.py) | |
| Accounts and invitations | [Accounts](../accounts.md) | [PeoplePage](../../frontend/src/views/settings/PeoplePage.vue) | [accounts](../../backend/slicebook/services/accounts.py), [links](../../backend/slicebook/services/links.py) | [0013](../adr/0013-accounts-without-email.md) |
| API tokens | [Get a token](../api.md#get-a-token) | [TokensPage](../../frontend/src/views/settings/TokensPage.vue) | [tokens](../../backend/slicebook/services/tokens.py), [access](../../backend/slicebook/api/access.py) | [0007](../adr/0007-sessions-and-tokens.md) |
| Your data | [Your data](../accounts.md#your-data) | [AccountPage](../../frontend/src/views/settings/AccountPage.vue) | [exports](../../backend/slicebook/api/v1/exports.py), [contributions](../../backend/slicebook/services/contributions.py) | [0011](../adr/0011-privacy-by-design.md) |
| Settings of the server | [Settings of the server](../reference.md#settings-of-the-server) | [ServerPage](../../frontend/src/views/settings/ServerPage.vue) | [instance](../../backend/slicebook/services/instance.py) | [0009](../adr/0009-settings-in-the-interface.md) |
| Address of visitors, HTTPS | [Proxy and HTTPS](../proxy.md) | [browser](../../frontend/src/browser.ts) | [http](../../backend/slicebook/core/http.py) | [0007](../adr/0007-sessions-and-tokens.md) |
| Activity log | [Your data](../accounts.md#your-data) | [ActivityPage](../../frontend/src/views/settings/ActivityPage.vue) | [audit](../../backend/slicebook/services/audit.py) | |
| Logs | [Troubleshooting](../troubleshooting.md), [Lines of the logs](../messages.md#lines-of-the-logs) | [LogsPage](../../frontend/src/views/settings/LogsPage.vue) | [logs](../../backend/slicebook/services/logs.py), [logging](../../backend/slicebook/core/logging.py) | [0024](../adr/0024-logs-to-show.md) |
| Copies and the check | [Back up](../backup.md) | [BackupPage](../../frontend/src/views/settings/BackupPage.vue) | [backups](../../backend/slicebook/services/backups.py), [checkup](../../backend/slicebook/services/checkup.py), [realign](../../backend/slicebook/services/realign.py) | [0037](../adr/0037-copies-and-checks.md), [0057](../adr/0057-a-copy-in-the-browser.md) |
| Files that say less | [After an update](../update.md#after-an-update) | [PoorerFiles](../../frontend/src/views/settings/PoorerFiles.vue) | [losses](../../backend/slicebook/services/losses.py), [said](../../backend/slicebook/metadata/said.py) | [0055](../adr/0055-files-that-say-less.md) |
| New versions | [Know about new versions](../update.md#know-about-new-versions) | [ReleasesDialog](../../frontend/src/components/ReleasesDialog.vue) | [updates](../../backend/slicebook/services/updates.py) | [0023](../adr/0023-new-versions.md) |
| Updating the database | [Go back](../update.md#go-back) | | [database](../../backend/slicebook/core/database.py), [migrations](../../backend/migrations/) | [0003](../adr/0003-local-sqlite.md) |
| Installed application, offline | [On a phone](../projects.md#on-a-phone) | [install](../../frontend/src/install.ts), [reach](../../frontend/src/reach.ts), [sw](../../frontend/offline/sw.js) | | [0033](../adr/0033-offline-says-so.md) |
| Commands | [Commands](../reference.md#commands) | | [`__main__`](../../backend/slicebook/__main__.py) | |
| Container | [Install](../install.md), [compose.yaml](../reference.md#composeyaml) | | [Dockerfile](../../Dockerfile), [entrypoint](../../docker/entrypoint.sh) | |

## Tests

The tests of the server are in [`backend/tests`](../../backend/tests/), in the same folders as the code. Those of the interface are in [`frontend/tests`](../../frontend/tests/), by page. Those that
drive a real browser are in [`e2e/tests`](../../e2e/tests/). The name of a test says what must stay true: it is a good place to look for how something behaves.
