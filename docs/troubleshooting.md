# Troubleshooting

A message on the screen? [Messages](messages.md) has all of them, word for word, with what to do. [Questions](questions.md) has short answers.

Start with the logs, in **Settings > Logs**. They say what went wrong, on the server and in the pages of your browser,
and hold no address, no username and no file name, so that you can show them to someone.

1. Choose **Detailed** under **Level of detail**, then do again what does not work. **Normal** only has what was changed,
   what was refused and what failed.
2. Come back, and **Refresh**. **Warnings and errors** leaves out the rest.
3. **Export** shows the text to give to someone who helps, with the versions in use. Copy it, or download it.

Lines delete themselves after 14 days, and sooner when there are many: the last 2 MB are kept. **Empty the logs**, in the
menu next to the title, does it at once.

When Slicebook does not start, or nobody can get in, the container has the same lines:

```bash
docker logs --tail 50 slicebook
```

Before you show them to anyone, remove the line with `setup_code`, if there is one. Whoever has that code can create the
first account in your place. There is none any more once an account exists, nor in **Export**.

Docker has no limit of its own for them: the `logging` lines of `compose.yaml` keep 10 MB at most. If your file is from
version 0.1.0, add them, then `docker compose up -d`.

There and in what you export, times are in UTC, like everything that the server keeps. The interface shows them in the
time zone of your browser.

## It does not start

| In the logs | What to do |
| --- | --- |
| `/library is not writable by 1000:1000` | `PUID` and `PGID` in `compose.yaml` must be allowed to write there. Change them, or the owner of the folder: `sudo chown -R 1000:1000 library`. On a Synology, [the group counts](install.md#on-a-synology-nas) |
| `/data is not writable` | The same, with `data` |
| `Bind mount failed`, `does not exist` | The folders must exist first, on a Synology above all: `mkdir -p data library` next to `compose.yaml` |
| `PUID=0 would run the application as root, which is refused` | Give the number of an ordinary user |
| `SQLITE_CANTOPEN`, `SQLITE_READONLY`, `SQLITE_IOERR` | `data` must be on a disk of the server itself, writable and not full. A network share does not suit a database |
| `Can't locate revision` | The database was changed by a newer version than this one: [Go back](update.md#go-back) |
| `port is already allocated` | Something else uses 8020: [choose another port](install.md#another-port) |

The container is shown as `unhealthy`, with `/bin/sh: 1: curl: not found` and nothing in the logs? A `healthcheck` with
`curl` was added to `compose.yaml`. Remove it: the image checks itself every 30 seconds, and holds no `curl`. To see what
the check says:

```bash
docker inspect --format '{{json .State.Health}}' slicebook
```

## I cannot get in

| What happens | What to do |
| --- | --- |
| The setup code is not accepted | Ask for it again: `docker exec slicebook python -m slicebook setup-code`. It changes if `data` was emptied |
| Wrong username or password | [Forgotten password](accounts.md#forgotten-password) |
| Too many attempts | Wait 15 minutes. If it happens to everyone at once, a proxy is not in the **Trusted proxies**: [Proxy and HTTPS](proxy.md#after-that) |
| The code of my phone is refused | Check that the clock of the phone, and the one of the server, are on time |
| Your access has ended | The sign-in that you put in front of Slicebook asks for you again: [Your own sign-in in front](proxy.md#your-own-sign-in-in-front) |
| The page says **Offline**, and the server is running | Your device does not reach it: another network, a VPN that is off, a proxy that stopped. Open `/api/v1/health` at the same address |
| Everyone was signed out | `secret.key` is not in `data` any more. The logs say it. Put it back from your [backup](backup.md). It is also what happens after an older copy of the database was put back |

## Files

| Message | What to do |
| --- | --- |
| The server cannot reach the library | The disk or the network share is not mounted, or not writable. Nothing is lost: mount it, and go on |
| This file is not in the library any more | It was moved or renamed by hand. Put it back at the same place, or restore it from a backup |
| The archive of a project was not made | It would have been incomplete. **Check now**, in **Settings > Backup**, says which file is missing: put it back, or delete its version |
| Only one file cannot be reached, and it is there | The logs say `the disk failed`, and the reason that the disk gave: [ask it in the place of Slicebook](#a-file-that-is-there-and-refused) |
| The disk did not give this file when Slicebook wanted to read it | The time, the filament and the settings that it shows may be missing or out of date. Slicebook asks again after a minute, then less and less often, and each time it starts. If it lasts, [ask it in the place of Slicebook](#a-file-that-is-there-and-refused) |
| The content does not match the extension | The file was cut short, or is something else. Export it again |
| This file is larger than the limit | **Largest file accepted**, in **Settings > Server** |
| There is not enough room left | **Settings > Server** says what is left on both disks: `data` holds the files that are being sent. **Empty the trash** gives back what was deleted, and **Largest first**, in **Projects**, shows [which projects take the most](projects.md#what-a-project-takes) |

### A file that is there and refused

An object can be on screen while its file is out of reach: its light copy is in `data`, not in the library. To see what
Slicebook is told, ask in its place, on the machine where Docker runs, with the folder of the file:

```bash
docker exec slicebook sh -c 'setpriv --reuid=$PUID --regid=$PGID --clear-groups stat "/library/desk-lamp/arm.stl"/*'
```

- `Permission denied`: give this file the same rights as those that work. On a Synology, `sudo synoacltool -get` followed by
  the path of a file shows its rights.
- `Stale file handle`: the machine lost track of the file on a network share. Mount the share again, then
  `docker compose restart`.

The logs may also say `the library denied a file that is there`: the machine answered from an outdated memory of the share.
Slicebook asked again and gave the file, so there is nothing to do.

If it comes back often with NFS, add `lookupcache=positive` to the options of the mount: the machine then asks the share before it
says that a file does not exist. With an LXC container, that is the mount of the host.

**Check now**, in **Settings > Backup**, finds all the others: they are said to be unreadable, and not missing.

## Objects

| What happens | What to do |
| --- | --- |
| This object cannot be shown here | The browser has no three-dimensional graphics (WebGL), or they are switched off. The file is intact |
| The file of a version is not in the library any more, or the server could not give it | A comparison needs the files of both versions, when a light copy is enough to show one. See [Files](#files) |
| A large object takes long to open | Only the first time: a light copy is then kept. Open it once from a computer |
| A 3MF shows its colours, then turns white | Only its preview has them: the program that made it did not write them with the shape. Export it again with its colours. In SolidWorks: File > Save As, the 3MF type, Options, then "Include appearances" and "Include materials". A slicer would show it white too. **Colour** gives it a single one |
| A G-code shows pictures and not an object | It holds movements and not a shape. Add the mesh next to it |

## Files sent by a slicer

The slicer shows the answer of Slicebook, after a number.

| What happens | What to do |
| --- | --- |
| The test fails with 401 | The key was not copied whole, has ended or was revoked. Make another one in **Settings > Account > My slicers** |
| The slicer has no icon for the connection | Some slicers hide it for some printers: see [which ones can send](projects.md#send-from-a-slicer) |
| It fails with 403 | The token can only read, or your account cannot add files there |
| It fails with 404, or shows a page | The address ends with `/s/send`. Copy it from the window that makes the key |
| 409, Slicebook never starts a print | Send with **Upload**, and not with **Upload and Print** |
| 413 | The file is larger than the limit in **Settings > Server**, or than what [your proxy](proxy.md) accepts in one go |

## Public links

| What happens | What to do |
| --- | --- |
| **Share** says **Sharing is not allowed for now** | An administrator allows it once, in **Settings > Server**: see [Allow it once](sharing.md#allow-it-once) |
| The link starts with `http://192.168...` | Give the **Public address** in **Settings > Server**, then create a new link |
| Visitors are asked to sign in by my proxy | It must let `/s/*` through: [Your own sign-in in front](proxy.md#your-own-sign-in-in-front) |
| A link worked, and does not any more | It has ended, was withdrawn, served as many times as it could, or who made it lost the project. **Settings > Public links** says which |
| No link works any more | An administrator stopped **Public sharing** in **Settings > Server**. They all come back when it is allowed again |

## Integrations and printers

[When it does not work](integrations.md#when-it-does-not-work) explains each message.

## Something else

A question? [Ask it in the discussions](https://github.com/WorldOfGZ/slicebook/discussions/new?category=q-a).

Something that does not work? In **Settings > Logs**, **Export** has a button that opens the
[form on GitHub](https://github.com/WorldOfGZ/slicebook/issues/new/choose) with your version: paste the text there. Leave out public links, tokens and personal files. A security problem goes through a
[private report](../SECURITY.md) instead.
