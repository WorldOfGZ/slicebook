# Messages

Every message that says that something did not work, word for word as the interface writes it, with what to do. Search this page for the words
that you see. [Troubleshooting](troubleshooting.md) starts from what happens instead, when there is no message.

The last column is the `code` that the [API](api.md#errors) gives for the same thing. It is also in the [logs](#lines-of-the-logs).

- [Sign in and accounts](#sign-in-and-accounts)
- [Files and the library](#files-and-the-library)
- [Projects, notes, prints and supplies](#projects-notes-prints-and-supplies)
- [Public links](#public-links)
- [Objects in three dimensions](#objects-in-three-dimensions)
- [Import, copies and checks](#import-copies-and-checks)
- [Integrations and printers](#integrations-and-printers)
- [New versions](#new-versions)
- [The server does not answer](#the-server-does-not-answer)
- [Lines of the logs](#lines-of-the-logs)

## Sign in and accounts

| Message | What to do | Code |
| --- | --- | --- |
| **Wrong username or password.** | Capitals count in the password, and not in the username. Lost it? [Forgotten password](accounts.md#forgotten-password) | `wrong_credentials` |
| **Too many attempts. Wait a few minutes, then try again.** | 5 wrong passwords make a username wait for 15 minutes. If it happens to everyone at once, a proxy is not in the [**Trusted proxies**](proxy.md#after-that) | `too_many_attempts` |
| **This account also needs a code from your authenticator application.** | [Two-step sign-in](accounts.md#two-step-sign-in) is on. Type the 6 digits, or a recovery code | `code_required` |
| **This code is not right. Check that the clock of your phone is on time, then try the next code.** | The clock of the server counts too. A code serves once. No phone any more? [Lost phone](accounts.md#lost-phone) | `wrong_code` |
| **This is not your current password.** | Type the one that you have now, and not the new one. On a public link, ask who sent it | `wrong_password` |
| **Nothing was done: your password is needed for this.** | You closed the window that asked for it. Start again, and type it | `confirm_password` |
| **You are signed out. Sign in again.** | The session [ended](accounts.md#stay-signed-in), someone closed it, or the token was revoked | `signed_out` |
| **This page is out of date. Reload it and try again.** | You signed out or in again in another tab | `csrf_failed` |
| **Your access has ended. Sign in again, then retry.** | It is not Slicebook that asks, but [the sign-in in front of it](proxy.md#your-own-sign-in-in-front) | `front_sign_in` |
| **Your account is not allowed to do this.** | [Who may do what](reference.md#who-may-do-what). An owner of the project, or an administrator, can give you another role | `forbidden` |
| **This username is already used.** | Choose another one. A disabled account keeps its name | `username_taken` |
| **No account has this username.** | To [share a project](projects.md#work-with-others) with someone, give their exact username. They need an account first | `unknown_account` |
| **This is the only administrator. Give the role to someone else first.** | In **Settings > People**, then try again. An instance always has one | `last_admin` |
| **This is the only owner of the project. Give someone else this role first.** | In **People**, in the menu of the project | `last_owner` |
| **This instance already has an account. Sign in instead.** | The first account exists, and the setup code serves no more. Not yours? [Make a new password](accounts.md#forgotten-password) from the server | `already_set_up` |
| **This is not the setup code. Copy it again from the container logs.** | `docker exec slicebook python -m slicebook setup-code` shows it. It changes when `data` is emptied | `wrong_setup_code` |
| **It may have expired, been withdrawn, or already been used. Ask for a new one.** | An invitation works for 7 days, a link for a new password for 1 day, and both of them once | `link_unknown` |

## Files and the library

| Message | What to do | Code |
| --- | --- | --- |
| **This file is larger than the limit chosen in the settings of the server.** | **Largest file accepted**, in **Settings > Server**. 500 MB at first | `too_large` |
| **There is not enough room left on the disk of the server.** | A file goes through `data` before it joins the library: both disks need room. [Find where to gain some](projects.md#what-a-project-takes) | `disk_full` |
| **This disk is nearly full. The next files may be refused.** | The same, in time | |
| **12 GB taken. The disk does not answer.** | In **Settings > Server**: the disk or the network share is away | |
| **The content does not match the extension. The file may be incomplete: export it again.** | It was cut short, or another kind of file was renamed. [Which formats are checked](reference.md#file-formats) | `wrong_content` |
| **All versions of a file keep the same extension. Add it as a new file instead.** | `arm.3mf` is not a version of `arm.stl`. Both can be in the project | `wrong_extension` |
| **This is not the same format as arm.stl.** | The same, before the file is sent | |
| **Another file of the project already has this name.** | Give it another name, or add it as a [version](projects.md#versions) of the other one | `name_taken` |
| **This file is not in the library any more. Someone may have moved or deleted it by hand.** | Put it back at the same place, or take it from your [backup](backup.md). **Check now**, in **Settings > Backup**, finds all of them | `file_missing` |
| **This file changed on the disk since it was sent. It was not restored.** | Something wrote over it, or the disk damages it. Take it from your backup, and [check the library](backup.md#check-the-library) | `file_damaged` |
| **The server cannot reach the library. Check that its disk or network share is mounted and writable.** | Nothing is lost. Mount it again and go on. If only one file does it: [A file that is there and refused](troubleshooting.md#a-file-that-is-there-and-refused) | `library_unavailable` |
| **The disk did not give this file when Slicebook wanted to read it. What it says may be missing or out of date. Slicebook tries again by itself.** | Nothing, unless it lasts: [A file that is there and refused](troubleshooting.md#a-file-that-is-there-and-refused) | |
| **What this file says could not be read. The file is intact.** | Its time, its weight or its preview are not known. The file is too large, or written in a way that Slicebook does not expect. Slice it again, or [report it](https://github.com/WorldOfGZ/slicebook/issues/new/choose) with the name and the version of the slicer | |
| **This photo cannot be read. Try a JPEG, PNG or WebP.** | Your browser cannot open it. Export it as a JPEG | `unreadable_photo` |
| **The file that you shared did not arrive. Share it once more.** | Only happens when a phone [shares a file](projects.md#share-files-from-a-phone) and the page takes more than two minutes to open | |

## Projects, notes, prints and supplies

| Message | What to do | Code |
| --- | --- | --- |
| **This item does not exist or has been deleted.** | Or you have no right to see it: Slicebook does not say which. Look in the **Trash**, or ask an owner of the project | `not_found` |
| **The address may be incomplete, or the item may have been deleted.** | The same, for a page | |
| **Some information is missing or not valid.** | A field is empty, or too long: [Limits](reference.md#limits) | `invalid_request` |
| **This action is not available here.** | For scripts: this address exists, with another method | `method_not_allowed` |
| **Someone changed this note in the meantime. Copy your text, reload the page, then try again.** | Two people, or two tabs, had the same note open. Nothing is lost on either side | `changed_meanwhile` |
| **The print journal is switched off in the settings of the server.** | An administrator switches the **Print journal** on in **Settings > Server**. What was written is still there | `journal_off` |
| **Too late to choose: this print has ended, or was just recognised. The home page is up to date.** | [Write the print down](printing.md#write-a-print-down) in its project, with **Fill in from the printer** | `job_gone` |
| **An item with this name is already on the list.** | Capitals, accents and spaces do not count. Use the one that is there | `article_exists` |
| **A project takes this item. Remove it from its projects first.** | Open its drawer: it names the projects that you see | `article_used` |
| **Another category has this name.** | Choose another one, or move the items to that category | `category_exists` |
| **The spools do not answer: nothing says how much is left.** | Spoolman is away. The rest of the window is right | |
| **This address only works on this computer. Open Slicebook at the address that your phone uses, or give a public address in the settings.** | For a [label](printing.md#a-label-on-a-box-or-an-object): open Slicebook at `http://` and the address of the machine, instead of `localhost` | |

## Public links

What the owner of a project sees:

| Message | What to do | Code |
| --- | --- | --- |
| **Public sharing is not allowed. An administrator can allow it in Settings > Server.** | [Allow it once](sharing.md#allow-it-once), for the whole instance | `sharing_off` |
| **Nobody can create a public link until an administrator allows it. Those that are there still work.** | The same | |
| **Public sharing is stopped. No link works until an administrator allows it again.** | The same. All the links come back when it is allowed again | |
| **This address only works on your network. For a visitor from outside, open Slicebook at its public address and create the link from there.** | Give the **Public address** in **Settings > Server**, or see [From home, for someone elsewhere](sharing.md#from-home-for-someone-elsewhere) | |

What a visitor sees:

| Message | What to do | Code |
| --- | --- | --- |
| **This link leads nowhere** | It ended, was withdrawn, served as many times as it could, or was copied without its end. The page does not say which, on purpose. **Settings > Public links** says it to the owner | `not_found` |
| **This link is protected** | The password is in the hands of who sent the link | `password_required` |
| **This link needs a password.** | It was typed more than 12 hours ago: type it again | `password_required` |
| **The page does not answer** | The server is off, or not reachable from there | `network` |
| **This download did not work. Try again later, or tell the person who gave you this link.** | The file is missing from the library, the disk is away, or its cleaning failed. The [logs](#lines-of-the-logs) say which | |
| **Something went wrong on the server. Try again later, or tell the person who gave you this link.** | An administrator finds the reason in **Settings > Logs** | `internal` |

## Objects in three dimensions

| Message | What to do |
| --- | --- |
| **This object cannot be shown here.** | The browser has no WebGL, or it is off, or the file is damaged. The file itself does not change: download it to check |
| **The comparison did not finish on this device.** | The objects are too large for its memory. Compare them on a computer |
| **The file of version 2 is not in the library any more. Someone may have moved or deleted it by hand.** | A comparison needs the files of both versions. Put it back, as for [any missing file](#files-and-the-library) |
| **The server could not give the file of version 2. Its logs say why.** | Look for `the disk failed` in the [logs](#lines-of-the-logs) |
| **This file cannot be drawn. It may be damaged.** | **Draw the missing pictures** could not read it. Open it in your slicer: if it does not open either, export it again |
| **This file does not hold the colours of its object: only its preview shows them. They were lost when it was exported.** | Export it again with its colours, or choose one with **Colour** |

## Import, copies and checks

| Message | What to do | Code |
| --- | --- | --- |
| **Left aside, because their content does not match their extension: arm.stl** | The project is there without them, and they are still in `_import`. They are damaged, or have the wrong extension | |
| **Too many files for one project. 340 files would stay in "_import": divide the folder before you start.** | One project takes 5000 files. Move some subfolders to folders of their own in `_import`, then choose **Refresh**. You may also start as it is | |
| **340 files were not imported, because there were too many for one project. They are still in "_import".** | The project is there without them. If the originals were erased, only these are left: import the folder again to make another project of them | |
| **In the export, but not in this folder: arm.stl** | The archive was not fully unpacked, or the file was moved. Unpack it again before you start | |
| **Imported, but no longer what was exported. Open them to check, their originals stay in "_import": arm.stl** | The file changed between the export and the import | |
| **This project was exported by a newer Slicebook, and a part of it would be lost here. Update this Slicebook, then import it.** | [Update](update.md). The folder stays as it is | `export_too_new` |
| **The archive was not made: a file of this project is not in the library any more. An administrator finds which one in Settings > Backup.** | Put the file back, or delete its version. An export is never incomplete without a word | |
| **The last copy could not be made.** | The reason is under it, most often the disk | |
| **The database could not be copied. The technical log says why.** | Look for `the database cannot be copied` in **Settings > Logs** | `copy_failed` |
| **The check did not go to its end.** | The library became unreachable meanwhile. Start it again | |

[Check the library](backup.md#check-the-library) explains what the check itself says of each file.

## Integrations and printers

| Message | What to do | Problem |
| --- | --- | --- |
| **The integration does not answer. Its state is in Settings > Integrations.** | Go and read it: it is one of those below | `integration_failed` |
| **A value is not accepted. Check the fields.** | An address starts with `http://` or `https://`, except the one of a Bambu Lab printer, which has neither. A currency has three letters | `wrong_settings` |
| **Nothing answers at this address. From the container, localhost is the container itself: use the address of the machine.** | Check the address and the port, from the server and not from your computer | `unreachable` |
| **Access is refused. Check the username and the password.** | Or the key, or the access code. For Klipper, see [`trusted_clients`](integrations.md#klipper) | `refused` |
| **It answers, but the printer is not ready. Switch it on, or try again in a moment.** | Moonraker is there, and Klipper is not | `not_ready` |
| **This is not the expected answer. Check the address.** | Something else answers there: check the port, and the kind of printer | `unexpected` |
| **Another printer answers at this address, and it did not get the code. Check the address. If you replaced the printer, type its access code again.** | For Bambu Lab. Your box gave this address to another printer: give yours a fixed one | `another` |
| **The saved settings do not fit any more. Save them again.** | After an update, or without the `secret.key` that protected the password | `settings` |
| **A mistake in the integration. The rest of Slicebook is not affected.** | [Report it](https://github.com/WorldOfGZ/slicebook/issues/new/choose) with the [logs](troubleshooting.md) | `internal` |

## New versions

| Message | What to do | Problem |
| --- | --- | --- |
| **GitHub does not answer. Check that the server can reach the Internet. It will try again in an hour.** | The container has no Internet, or no DNS. All the rest works without it | `unreachable` |
| **GitHub refuses for now, often because too many requests come from your connection. It will try again in an hour.** | Nothing to do | `refused` |
| **GitHub names no version. It will try again in an hour.** | Something between the server and GitHub changes the answer | `unexpected` |

## The server does not answer

| Message | What to do | Code |
| --- | --- | --- |
| **Slicebook does not answer from this device. Nothing is kept here, so that you never see something out of date.** | Your device does not reach the server. See [I cannot get in](troubleshooting.md#i-cannot-get-in) | |
| **The server does not answer. Check that the container is running.** | `docker ps` shows it, and `docker logs --tail 50 slicebook` says why it stopped. A proxy that answers in its place does the same | `network` |
| **The server is running but its database does not respond. Check the data volume.** | `data` is full, not writable, or on a network share. It must be on a [local disk](install.md#what-is-where) | `unavailable` |
| **Something went wrong on the server. Try again. If it happens again, an administrator finds the reason in Settings > Logs.** | It is a mistake of Slicebook. **Export** the logs, and [report it](https://github.com/WorldOfGZ/slicebook/issues/new/choose) | `internal` |

When the container does not start at all, the message is in `docker logs`: [It does not start](troubleshooting.md#it-does-not-start).

## Lines of the logs

The logs are in English only. As **Export** writes them, each line has a date in UTC, a level, the part of the program that wrote it, what happened, and
a few details written `name=value`.

`request` is the most common line. It says what was asked, and how it went:

```text
2026-12-26 09:14:02 INFO    core.http: request method=POST path=/api/v1/session status=401 code=wrong_credentials duration_ms=212.4
```

`code` is one of those of this page, and `fields` names the values that were refused. **Normal** leaves out what was only read and went well.

| Line | What it means |
| --- | --- |
| `cannot start` | Slicebook stopped at once. The lines under it say where: [It does not start](troubleshooting.md#it-does-not-start) |
| `no account yet, open Slicebook and enter this code` | A new instance. `setup_code` is what the first page asks for |
| `secret.key is missing from the data folder` | Put it back from your [backup](backup.md), or everyone signs in again and API tokens stop working |
| `database unreachable` | `data` is full, not writable, or on a network share |
| `the disk failed` | A disk or a share refused something. `error` is its answer: `ENOSPC` is a full disk, `EACCES` a right that is missing, `ESTALE` a share to mount again, `EIO` a disk that fails |
| `a file is missing from the library` | Someone moved or deleted it by hand. The `request` line next to it says which version |
| `the library denied a file that is there` | The machine answered from an outdated memory of a network share. Slicebook asked again: nothing to do, unless it [comes back often](troubleshooting.md#a-file-that-is-there-and-refused) |
| `a file cannot be read` | Found by the check of the library: the disk fails on this file |
| `a file could not be read` | What a file says was not found. `reason` is a time that was too long, or an exit code: -9 means that the machine lacks memory |
| `the details of a file make no sense` | The same: the file is damaged, or its slicer writes something new |
| `a file says less than it did` | An update had it read again, and found less. `lost` says what, with the number of the plate: `picture:2`. See [After an update](update.md#after-an-update) |
| `the history of a folder is too long to be read` | The `_slicebook.json` of a folder in `_import` is over 20 MB: the folder is imported as an ordinary one, without its history |
| `the pictures cannot be listed` | `data/pictures` is not readable |
| `analysis failed` | A mistake while reading a sliced file. The file is kept |
| `an integration failed` | `problem` is one of those of [Integrations and printers](#integrations-and-printers). With an `error`, it is a mistake of Slicebook |
| `the jobs of a printer cannot be read` | The printer, or what answers in its place, gave jobs that make no sense. It is shown as away, and the other printers are not affected |
| `looking at a printer failed`, `looking at printers failed` | A mistake while reading a printer. Slicebook tries again by itself |
| `no answer about new versions`, `looking for updates failed` | GitHub did not answer. Slicebook asks again later |
| `import failed` | `code` says why. The folder is still in `_import` |
| `the check of the library failed` | It stopped before the end. Start it again |
| `the database cannot be copied`, `no copy of the database` | The daily copy was not made. Often a full disk |
| `no copy of the database before the update` | The update went on without one, and `reason` says why. To [go back](update.md#go-back), you need a daily copy or your own backup |
| `daily clean-up failed`, `size of the photos`, `spools of older prints` | Work of the background. Slicebook does it again later |
| `a session was closed: a key that was replaced was used again` | [Two browsers had the same session](accounts.md#stay-signed-in) |
| `an older copy of the database was put back` | The first start after you [got a copy back](backup.md#get-it-back). Everyone signs in again, and what was withdrawn since that day has to be withdrawn again |
| `the copies of a project failed` | Its notes or its `_slicebook.json` could not be written in the library. The database is right, and Slicebook tries again every day |
| `the interface had a problem` | A page of the browser failed. `page` says which one |
| `unhandled error` | A mistake of Slicebook. [Report it](https://github.com/WorldOfGZ/slicebook/issues/new/choose) with the lines under it |

A line that has `error` and a list of places in the program is what helps the most in a report. Lines that say that a printer does not answer, or answers
again, are no problem: it is switched off for the night.
