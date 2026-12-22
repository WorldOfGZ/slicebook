# Back up

Two folders, next to `compose.yaml`, hold everything:

- `data`: the database, and `secret.key`. **Copy the whole folder.** Without the key, everyone signs in
  again, and tokens, public links, two-step sign-in and the passwords of integrations stop working.
- `library`: your files.

## Make a copy

Stop Slicebook, copy, start it again:

```bash
# A few seconds without Slicebook, so that nothing changes during the copy
docker compose stop
# Both folders, in one file named after today
tar czf slicebook-$(date +%F).tar.gz data library
docker compose start
```

Add `sudo` before `tar` if it is not allowed to read `data`. If your library is elsewhere, or too big for an
archive, copy it with the tool that you use for the rest: `rsync`, restic, Borg, the one of your NAS.

Slicebook must be stopped while `data` is copied: a copy of a database in use may be damaged. A snapshot of the
whole disk (ZFS, Btrfs, LVM, a virtual machine) can be taken while it runs, if `data` is in it as one piece.

Keep the copy on another machine. It holds everything, keys included: encrypt it if it leaves your home.

## Get it back

On the same machine or on a new one, put `compose.yaml` and the two folders together, then start:

```bash
tar xzf slicebook-2026-12-22.tar.gz
docker compose up -d
```

Accounts, links and settings are as they were. Try it once before you need it: another folder, another port
and another `container_name` are enough.

## Only the library is left

Each project folder also holds its history, in `_slicebook.json`. If `data` is lost, start with a new instance and
an empty library, copy the old project folders into `library/_import`, and
[import them](library.md#import-folders). Files, versions, comments, notes, photos, links, tags and prints
come back. Accounts, public links and settings do not.
