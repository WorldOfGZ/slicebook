# Settings, limits and formats

Everything that has a number or a list, in one place. The other pages say how to use it.

- [Where each setting is](#where-each-setting-is)
- [Settings of the server](#settings-of-the-server)
- [Kept by your browser](#kept-by-your-browser)
- [Who may do what](#who-may-do-what)
- [File formats](#file-formats)
- [Limits](#limits)
- [How long things last](#how-long-things-last)
- [Commands](#commands)
- [compose.yaml](#composeyaml)
- [Network](#network)
- [What is in the data folder](#what-is-in-the-data-folder)
- [Browsers and devices](#browsers-and-devices)

## Where each setting is

There is no configuration file. `compose.yaml` only says what the container needs to start, and everything else is under
**Settings**, at once and without a restart.

| Page | Who sees it | What is there |
| --- | --- | --- |
| **Account** | Everyone | Password, username, two-step sign-in, signed-in browsers, language, theme, slicers, sending from a slicer, installing the application, your data, deleting your account |
| **Public links** | Everyone | The links of the projects that you own. An administrator sees all of them |
| **API tokens** | Everyone | The keys of your scripts and of your slicers |
| **About** | Everyone | Version, licence, source code, where to write about a problem |
| **People** | Administrators | Accounts, roles, invitations, links for a new password |
| **Printers** | Administrators | The printers to follow, and what each one costs |
| **Integrations** | Administrators | Spoolman and Cost |
| **Import** | Administrators | Folders that wait in `library/_import` |
| **Backup** | Administrators | The daily copy and its download, the check of the library, and the files that say less since an [update](update.md#after-an-update) |
| **Server** | Administrators | What the next table lists |
| **Activity** | Administrators | Who signed in, and what was changed |
| **Logs** | Administrators | What the application did, to understand a problem |

## Settings of the server

In **Settings > Server**, except the last two. The name in the last column is the one of the [API](api.md), in `/settings`.

| Setting | At first | Choices | What it does | API |
| --- | --- | --- | --- | --- |
| **New versions** | Asked once on the home page | On or off | Ask GitHub once a day whether [a version is out](update.md#know-about-new-versions) | `check_updates` |
| **Public address** | None | `https://` or `http://` and a name, without a folder | [Public links](sharing.md) and the codes of [labels](printing.md#a-label-on-a-box-or-an-object) and of [build sheets](projects.md#on-paper) start with it | `public_address` |
| **Public sharing** | Not allowed yet | **Allow** or **Stop** | [Public links](sharing.md#allow-it-once), for the whole instance | `public_sharing` |
| **Who to contact** | Nobody | One line, 200 characters | Shown on public pages, on invitations and in every account | `contact` |
| **Trusted proxies** | None | 50 addresses or networks | Whose word is taken for [the address of visitors](proxy.md#after-that) | `trusted_proxies` |
| **Life of the activity log** | 90 days | 30, 90 or 365 days. By the API, from 1 to 3650 | Older lines are erased | `audit_days` |
| **Life of the trash** | 30 days | 7, 30 or 90 days. By the API, from 1 to 365 | What was deleted longer ago is erased from the disk | `trash_days` |
| **Print journal** | On | On or off | Off, [prints](printing.md) are hidden and not deleted | `print_journal` |
| **Largest file accepted** | 500 MB | From 1 to 100000 MB | A larger file is refused | `max_upload_mb` |
| **Daily copy**, in **Settings > Backup** | On | On or off | A [copy of the database](backup.md) every day | `daily_copy` |
| **Level of detail**, in **Settings > Logs** | Normal | **Errors only**, **Warnings**, **Normal** or **Detailed** | How much the [logs](troubleshooting.md) say: `error`, `warning`, `info` or `debug` | `log_level` |

The same page also shows the **Version**, what the **Data** and the **Library** take on their disks, and whether the **Connection** is encrypted.

A shorter life erases what is older within a day, for good. The page says so before you save.

## Kept by your browser

These choices belong to the browser that you use, and not to your account: another device starts with its own.

| Choice | Where | At first |
| --- | --- | --- |
| **Language** | **Settings > Account**, under **Display**, and on the page that signs in | The one of the browser, or English |
| **Theme**: **Automatic**, **Light** or **Dark** | The same places | Automatic: the one of the device |
| **My slicers** | **Settings > Account** | None |
| **Size of the objects**: **Same scale** or **Fitted** | **Projects** | Same scale |
| **Order** of the projects | **Projects** | **Last changed** |
| **Format** of the labels | The window of **Print a label** | 50 x 30 mm |

The interface is in English and in French.

## Who may do what

### In the instance

| | **Viewer** | **Member** | **Administrator** |
| --- | --- | --- | --- |
| Open the projects shared with them, and take their files | Yes | Yes | All the projects |
| Create a project, send files without a project | No | Yes | Yes |
| Read the supplies and their prices | Yes | Yes | Yes |
| Change the supplies | No | Yes | Yes |
| See the spools, and the printers at work | No | Yes | Yes |
| Read the name of a print that Slicebook does not know | No | No | Yes |
| Make an API token | Yes | Yes | Yes |
| Accounts, settings, integrations, import, copies, logs | No | No | Yes |

A viewer stays a viewer everywhere, also in a project that gives them another role.

### In a project

| | **Viewer** | **Editor** | **Owner** |
| --- | --- | --- | --- |
| Look, download, open in a slicer, export the project | Yes | Yes | Yes |
| Leave the project | Yes | Yes | Yes, unless they are the only owner |
| Files, versions, notes, photos, links, supplies of the project | No | Yes | Yes |
| Title, description, tags, status, author and licence, picture | No | Yes | Yes |
| Write prints down, fill the list **To print** | No | Yes | Yes |
| Tick the build sheet. Everyone can print it | No | Yes | Yes |
| Old versions of notes | No | Yes | Yes |
| Bring back what was deleted in the project | No | Yes | Yes |
| Public links, people, deleting the project and bringing it back | No | No | Yes |

An administrator is an owner of every project.

### With a token

A [token](api.md#get-a-token) does what its owner may do, within its rights:

| Rights | May |
| --- | --- |
| **Read only** | Read |
| **Read and write** | Read and change |
| **Administration** | The same, and the settings, the integrations, the printers, the copies and the logs. Only an administrator can make one |
| **Send files from a slicer** | Send files, and nothing else |

None of them can invite someone, change or delete an account, choose a password, turn two-step sign-in on or off, nor make another token: this takes a
browser. A token limited to one project only opens the addresses under `/projects/` of that project. It learns nothing of the others, such as a file
that is already there, and does not change the price of an [item](projects.md#supplies) that they may take too.

## File formats

Slicebook keeps any file. The extension says the role that it gets first, which the menu of the file can change.

| Role | Extensions |
| --- | --- |
| **Source** | `.3dm` `.blend` `.dwg` `.dxf` `.f3d` `.f3z` `.fcstd` `.iam` `.iges` `.igs` `.ipt` `.scad` `.shapr` `.skp` `.sldasm` `.slddrw` `.sldprt` `.step` `.stp` |
| **Mesh** | `.3mf` `.amf` `.glb` `.obj` `.ply` `.stl` |
| **Sliced file** | `.bgcode` `.ctb` `.gcode` `.gcode.3mf` `.gco` `.goo` `.sl1` `.sl1s` `.ufp` |
| **Other** | Anything else |

What Slicebook does with some of them:

| | Formats |
| --- | --- |
| Shown in three dimensions, measured and compared | `.stl` `.obj` `.3mf` |
| Shown by the pictures of their plates | `.gcode.3mf`, `.ufp`, and G-code when the slicer put a picture in it |
| Shown by the preview that the file holds | SolidWorks since 2015, FreeCAD |
| Time, weight, filaments, plates and settings | `.gcode` `.gco` `.bgcode` `.gcode.3mf` `.ufp`, and the `.3mf` of a slicer for its settings and its plates. Those of Cura [say more or less](projects.md#files-of-cura) |
| Cleaned before a visitor gets them | `.3mf` `.gcode.3mf` `.gcode` `.gco` `.bgcode` `.step` `.stp` `.stl` `.obj` `.jpg` `.jpeg` `.png` `.webp` |
| Refused when the content is something else | `.3mf` `.gcode.3mf` `.f3z` `.fcstd` `.ufp` `.stl` `.step` `.stp` `.bgcode` `.gcode` `.gco` `.obj` |

- STEP, IGES, Fusion or OpenSCAD files are kept and not drawn. Add an STL or a 3MF next to them to see the object.
- Files of resin printers (`.ctb`, `.goo`, `.sl1`) are kept, and nothing is read in them.
- Slicebook never converts a file, and never changes one.
- A photo of a project can be anything that your browser can open. It is drawn again as a JPEG of 2560 pixels at most before it is sent. By the API,
  it is a JPEG, a PNG or a WebP.

## Limits

| What | Limit |
| --- | --- |
| A file | 500 MB, [adjustable](#settings-of-the-server) |
| A piece of a file, by the API | 16 MB. The interface sends 8 MB, and less when a proxy refuses |
| Any other request | 2 MB |
| Requests | 1200 in a minute, for one address or one token |
| Wrong passwords or codes | 5 for a username, or for a public link from one address, then 15 minutes of waiting |
| Checks of a password, a code or a link, for whoever is not signed in | 20 in a minute for one address |
| Tries of the password of one public link, from everywhere | 100 in an hour |
| Username | From 2 to 64 characters: letters without accents, digits and `. _ - @ +`. Capitals do not count |
| Password | From 8 to 256 characters. No other rule: a weak one is shown, and not refused |
| Title of a project | 120 characters |
| Description | 5000 characters |
| Tags | 20 for a project, 40 characters each |
| Comment of a version | 2000 characters |
| Note | 200000 characters |
| Name of a file | 255 characters. The disk keeps the first 100 or so |
| Address of a link | 2000 characters, in `http://` or `https://` |
| Prints of one line of **To print** | 99 |
| How many times an object takes a file, or a print makes an object | 999 |
| Of one item in a project | 9999 |
| Objects of a build sheet | 99 |
| Spools in one print | 32 |
| An imported folder | 5000 files, subfolders included, exported by Slicebook or not. The others stay where they are, and the list [says how many](library.md#import-folders) |
| The `_slicebook.json` of an imported folder | 20 MB. Beyond that, the files come without their history |
| A text that becomes a note when it is imported | 200 KB. A larger one is kept as a file |
| Photos proposed from a 3MF | 24 |
| Plates of a sliced file that have their picture | 100 |
| Date of a print | From 1984 to 2100 |
| An object that is drawn | One kilometre across, and 20 million triangles for a 3MF |
| Drawing of a missing picture on a phone | Files up to 60 MB |
| Pauses, printed supports and objects of a G-code | 20 seconds of reading, which is a `.gcode` of several hundred MB, or a `.bgcode` of some 50 MB on a recent computer. Beyond that, only its settings show |
| Largest number of downloads of a public link | 100000 |
| Room that Slicebook leaves on a disk | 100 MB: a file that would need them is refused, and so is a cleaned copy for a visitor |

There is no limit on the number of projects, files, versions, accounts or printers.

## How long things last

| What | How long |
| --- | --- |
| A session with **Stay signed in** | 30 days after the last visit, 90 days in all |
| A session without it | Until Slicebook is closed. If the browser did not say so, one hour without news. 7 days in all |
| The password, before it is asked again for a sensitive action | 15 minutes |
| An invitation | 7 days, once |
| A link for a new password | 1 day, once |
| A public link | 7 days, 30 days, 1 year or no limit. By the API, from 1 to 3650 days |
| The password of a public link, once typed | 12 hours, as long as the page is open |
| An API token | 30 days, 90 days, 1 year or no limit. By the API, from 1 to 3650 days |
| The address that a slicer gets to open a file | 5 minutes |
| A file that is being sent, when it stops | 1 day |
| A file that waits **To sort** | No limit |
| The trash | 30 days, [adjustable](#settings-of-the-server) |
| The activity log | 90 days, [adjustable](#settings-of-the-server) |
| The logs | 14 days, and the last 2 MB |
| The daily copies of the database | The last 7. Once they are switched off, 30 days |
| The copies made before an update | The last 3, 30 days at most, 200 MB together |
| A print that a printer finished, proposed on the home page | 7 days |
| A cleaned copy of a shared file | 7 days, then made again when someone asks for it |
| Versions of files, prints, notes and their history | No limit |

How often Slicebook asks something:

| What | How often |
| --- | --- |
| A printer | Every 5 seconds while it works, 20 while it waits, 60 while it does not answer |
| The spools and their prices, for costs | Once a minute at most, and only while someone looks |
| The catalogue of filaments of Spoolman | Once a day at most |
| GitHub, for a new version, when it is allowed | Once a day, and at every start |

## Commands

On the machine where Docker runs. Add `sudo` where Docker asks for it.

| Command | What it does |
| --- | --- |
| `docker exec slicebook python -m slicebook setup-code` | Shows the code that creates the first account. Nothing once there is an account |
| `docker exec slicebook python -m slicebook new-password` | Makes a link to choose a new password, valid for a day |
| `docker exec slicebook python -m slicebook new-password --two-step-off` | The same, and turns two-step sign-in off |
| `docker exec slicebook python -m slicebook two-step-off` | Turns two-step sign-in off, for a lost phone |
| `docker exec slicebook python -m slicebook backup` | Copies the database now, and writes where the copy is, for a script |
| `docker exec slicebook python -m slicebook check-library` | Reads every file again, and lists those that are missing or damaged |
| `docker logs --tail 50 slicebook` | The last lines of the logs, also when Slicebook does not start |

- `new-password` and `two-step-off` take a username at the end. Without one, they serve the only administrator. When there are several, they
  give their names.
- `backup` and `check-library` end with an error when something is wrong, so that a script knows.
- `slicebook` is the `container_name` of `compose.yaml`. If you changed it, change it here too.

## compose.yaml

| Line | What it is |
| --- | --- |
| `image` | The version: see [Stay on a version](update.md#stay-on-a-version) |
| `ports` | `"8020:8020"`. Only change the first number: [Another port](install.md#another-port) |
| `./data:/data` | The database and its key. A local disk, never a network share |
| `./library:/library` | Your files. A NAS is fine |
| `PUID` and `PGID` | Who owns the files on the machine, 1000 at first. 0 is refused |
| `restart` | Starts again with the machine, unless you stopped it |
| `logging` | 10 MB of logs at most for the container |
| `read_only`, `tmpfs`, `cap_drop`, `cap_add`, `security_opt` | Protection: nothing is writable outside of the two folders. Keep them |

The image is made for `amd64` and `arm64`. It is at `ghcr.io/worldofgz/slicebook`. Variables that start with `SLICEBOOK_` exist in it for its tests: they are not
settings.

## Network

What has to reach Slicebook:

| Port | For |
| --- | --- |
| 8020 | Everything: the interface, the API, public links and slicers. Plain HTTP, with [HTTPS in front](proxy.md) if you want it |

What Slicebook reaches, only once you switch it on:

| Where | Port | For |
| --- | --- | --- |
| Spoolman | The one of its address, often 7912 | Reading spools |
| A Klipper printer | The one of Moonraker, often 7125 | Reading what it does |
| A Bambu Lab printer | 8883 and 990 | Reading what it does, and the start of the file that it prints |
| `api.github.com` | 443 | New versions |

Without them, Slicebook works on a network that has no Internet at all.

`/s/*` is public. Everything else needs an account, except `/api/v1/health`, which says whether Slicebook is well.

## What is in the data folder

| Name | What it is | Without it |
| --- | --- | --- |
| `slicebook.db`, `-wal`, `-shm` | The database | Everything but your files is lost: [get a copy back](backup.md#get-it-back) |
| `secret.key` | The key that protects its secrets | Everyone signs in again. API tokens and public links have to be made again, two-step sign-in [turned off on the server](accounts.md#lost-phone), and the passwords of integrations typed again |
| `backups/daily` | The copies of every day, with the key | They are made again from the next day |
| `backups` | The copies made before an update | You cannot [go back](update.md#go-back) |
| `pictures`, `previews` | Drawings, light copies, small photos, cleaned copies | They come back by themselves, except the drawings of objects: [draw them again](projects.md#draw-the-missing-pictures) |
| `uploads` | Files on their way | They have to be sent again |
| `logs` | The logs | Nothing is lost |
| `setup-code` | The code of the first account, until it exists | Another one is made |

[Library](library.md) says what is in the other folder.

## Browsers and devices

- Any recent Firefox, Chrome, Edge or Safari, on a computer, a tablet or a phone. Slicebook is tested with the engines of Chrome and of Safari.
- Objects in three dimensions need WebGL, which browsers have on by default.
- Opening a file in a slicer, and sending from one, need a computer.
- Installing Slicebook as an [application](projects.md#install-it-as-an-application), and the page that says **Offline**, need an address in
  `https://`.
- Sharing a file from the phone to Slicebook needs Android, with the application installed by Chrome.
- On an object: drag to turn it, use the wheel or two fingers to zoom, the left and right arrows to turn it with the keyboard, Escape to leave the whole
  screen.
