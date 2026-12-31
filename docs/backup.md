# Back up

Two things to copy, and nothing to stop:

- The database: Slicebook makes a copy of it every day, in `data/backups/daily`. It holds the accounts, the projects, the notes, the
  prints and the settings, with the key that protects them. The last 7 are kept. If you switch the daily copy off, those that are there are
  deleted after 30 days, the ones that you made by hand included: take elsewhere what you want to keep.
- The library: your files, in `library`. They never change once they are there, so any tool can copy them at any time.

These copies are on the same disk as Slicebook. **Take both folders elsewhere.** Another machine, a NAS, an external disk.

## Every day, by itself

With the tool that you use for the rest: restic, Borg, rsync, the one of your NAS. Give it `library` and `data/backups/daily`. For
example, every night:

```bash
# Without --delete, what is deleted here by mistake is still there
rsync -a library data/backups/daily /mnt/other-disk/slicebook/
```

The copy holds everything about people, keys included: encrypt it if it leaves your home.

**Settings > Backup** says when the last copy was made, and why one could not be: the disk is too full, for example. **Copy now** makes one
at once, before you try something. A script can ask for it, and gets its path and nothing else:

```bash
docker exec slicebook python -m slicebook backup
```

![The page of the copies: the date of the last one, and the check of the library](images/settings-backup.webp)

## Take a copy with your browser

**Download**, next to **Last copy** in **Settings > Backup**, saves the last copy of the database on the device that you are using. It is handy when
the folders of the server are hard to reach, and before you change something important. **Copy now** first, if you want what was done today.

- Your password is asked again, unless you typed it less than 15 minutes ago, and the activity log says who took the copy.
- Whoever has this file can read everything in it, with the key that protects it. Keep it in a safe place, and delete it when it is of no use any more.
- Over plain HTTP, it crosses your network without encryption. Do it at home, or over HTTPS.
- Your files are not in it. Copy `library` as well, or [export](library.md#export-a-project) the projects that matter most.

It does not replace a copy made every day by a tool: nobody thinks of it every day.

## Get it back

### On the same machine

Something was deleted, or the database is damaged. Choose the copy of the right day in `data/backups/daily`, then:

```bash
docker compose stop
# What was not written into the database yet belongs to the one you replace
rm -f data/slicebook.db-wal data/slicebook.db-shm
# Use the name of your own copy
tar xzf data/backups/daily/slicebook-20261224-031200.tar.gz -C data
docker compose start
```

Add `sudo` before `rm` and `tar` if they are not allowed to write in `data`.

The library went on since that copy, so Slicebook puts it back in order when it starts. What was renamed or deleted since goes back
where it was, trash included. Only what was erased for good is missing: **Check now** says which files, and the copy of your library
has them.

What was done since that copy is lost, but its files stay in `library`. A project that was created since is still a folder there: move
it into `library/_import` to [bring it back](library.md#import-folders).

What was deleted since that copy is back too, accounts and public links included. If someone asked you to delete theirs, delete it again.
What was withdrawn is back as well: an API token, access to a project, a role, an old password. Look at them before you open the instance
to others. Everyone signs in again, because a copy holds no session, and invitations have to be made again.

### On a new one

Put `compose.yaml` and your copy of `library` together, unpack the last copy of the database, then start:

```bash
mkdir data
tar xzf slicebook-20261224-031200.tar.gz -C data
docker compose up -d
```

Accounts, public links and settings are as they were, and everyone signs in again. Pictures are not in the copy: those of sliced files come back by themselves, and
the menu of **Projects** [draws the others](projects.md#draw-the-missing-pictures).

Try it once before you need it: another folder, another port and another `container_name` are enough.

## Check the library

A disk that fails says nothing. **Check now**, in **Settings > Backup**, reads every file again and compares it with what you sent. It
goes on without you, and changes nothing. A few minutes for a small library, hours for a very large one on a network share.

| It says | What happened | What to do |
| --- | --- | --- |
| **Not there any more** | Someone moved, renamed or deleted it by hand | Put it back at the same place |
| **Not the content that was sent** | A program wrote over it, or the disk damaged it | Replace it with the one of your copy |
| **The disk cannot read it** | The disk is failing | Look after the disk first |

Check before you delete old copies: a damaged file ends up in the new ones too. A script gets the same list, and an error when a
file needs you:

```bash
docker exec slicebook python -m slicebook check-library
```

Photos have no fingerprint: the check only says when one is missing. What is in the trash is not checked.

Under the check, **What your files say** is about something else: files that are intact, and that Slicebook reads less well since an
[update](update.md#after-an-update).

## With Slicebook stopped

The whole `data` folder can be copied too, as before, once Slicebook is stopped. It brings the pictures as well:

```bash
docker compose stop
# Both folders, in one file named after today
tar czf slicebook-$(date +%F).tar.gz data library
docker compose start
```

Never copy `data/slicebook.db` while Slicebook runs: that copy may be damaged. A snapshot of the whole disk (ZFS, Btrfs, LVM, a virtual
machine) can be taken while it runs, if `data` is in it as one piece.

## Only the library is left

Each project folder also holds its history, in `_slicebook.json`. If `data` is lost with its copies, start with a new instance and
an empty library, copy the old project folders into `library/_import`, and
[import them](library.md#import-folders). Files, versions, comments, notes, photos, links, tags, supplies and prints
come back. Accounts, public links and settings do not.
