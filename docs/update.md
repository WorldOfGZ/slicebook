# Update

## To a new version

1. Read what changed, above all what has to be done first. The [releases](https://github.com/WorldOfGZ/slicebook/releases)
   say it. Slicebook can tell you too, see [below](#know-about-new-versions).
2. In the folder of `compose.yaml`:

   ```bash
   docker compose pull && docker compose up -d
   ```

It takes a few seconds. Nobody is signed out. A file that is being sent goes on by itself. Pages that are open say **Offline**
meanwhile, then come back with the new version.

There is no cache to clear: a browser checks the page each time it opens it, and the name of every script and style changes
with what is in it. A tab that stayed open takes the new version by itself when you go to another page. This starts with 0.3:
load again the tabs that were open with an older one.

You can skip versions. When an update changes the database, Slicebook first keeps a compressed copy of it in
`data/backups`: the last 3, for 30 days. It is there to undo an update, and does not replace a
[backup](backup.md).

## After an update

A new version often finds more in your files. It then reads them again, in the background: a few minutes, or hours for a very large
library on a network share. What was known stays on the screen meanwhile.

**Settings > Backup** says how many are left, under **What your files say**. A file that says less than before, a plate without its picture
for example, is listed there with what is missing:

1. **Read them again**. A disk that was slow or away is enough to miss something.
2. Something is still missing? [Check the library](backup.md#check-the-library): a damaged file has to be replaced.
3. The file is intact? Slicebook is at fault. [Tell us](https://github.com/WorldOfGZ/slicebook/issues/new/choose), with what is missing, the
   slicer that made the file, and the text of **Settings > Logs**, which names no file.

Once a later version corrects it, **Read them again** takes the files off the list, unless the update had them read already. **Empty the list**, in
the menu next to the title, gives up on what is missing.

## Know about new versions

The home page asks the question once. If you say yes, your server asks GitHub for the last version, once a day and
when it starts. GitHub sees the IP address of your connection and the name `Slicebook`, and nothing about your instance. Nothing updates by
itself.

Administrators then see a label when a version is out. It opens what changed since yours, with what to do before
the update first. **Settings > Server** changes the answer, and shows what the version in use brought.

## Stay on a version

`latest` in `compose.yaml` follows every release. To choose, replace it:

| Tag | You get |
| --- | --- |
| `latest` | Every release |
| `0.1` | Only the fixes of 0.1 |
| `0.1.2` | This one, until you change it |

Slicebook is young, and its versions start with 0 until it has been used enough to be called stable. From 0.1 to 0.2,
something may have to be done first: the release says it.

## Go back

Look in `data/backups` first.

**No copy of the day of the update.** The database did not change: ask for the old version in `compose.yaml`, then
`docker compose up -d`. If the old version does not start, the database did change, and the disk was too full for a copy:
the logs of the update say it. Go back to the new version, or to your own [backup](backup.md).

**There is one.** The old version cannot read the new database. Put back the copy that was made just before:

```bash
docker compose stop
# What was not written into the database yet belongs to the new version
rm -f data/slicebook.db-wal data/slicebook.db-shm
# Unpack the copy over the database
gunzip -c data/backups/slicebook-20261222-154024-0010.db.gz > data/slicebook.db
```

Use the name of your own copy. Everyone signs in again after that, and what was withdrawn since, such as an API token, has to
be [withdrawn again](backup.md#on-the-same-machine). Then ask for the old version in `compose.yaml`, for example
`ghcr.io/worldofgz/slicebook:0.1.2`, and:

```bash
docker compose up -d
```

What was done since the update is lost, but files stay in `library`. A project that was created since is still a
folder there: move it into `library/_import` to [bring it back](library.md#import-folders).
