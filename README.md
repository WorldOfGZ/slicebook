# Slicebook

A self-hosted manager for your 3D printing projects. It keeps the files that matter, every
version of them, and what you need to print them again months later.

> **Early development.** Accounts and projects work: files and their versions in three dimensions,
> comparison of two versions, time and weight of sliced files, notes, photos, public links, search,
> import and export, and an optional print journal. Printers come later. There is no release yet.

## What it will do

- **Projects** gather source files, meshes, sliced plates, notes, images and links.
- **Versions** are never overwritten. Each has its number, date, comment and origin.
- **Your folders stay yours.** The library is a plain tree of named files, readable without
  Slicebook.
- **Share** a project or a version with a link that you can withdraw.
- **Write down a print** when it is worth it: machine, spool, result, photo. Nothing is recorded
  behind your back.
- **Connect**, if you want to, Klipper / Moonraker, Bambu Lab and Spoolman.

## Private by design

No telemetry, no account elsewhere, no e-mail address to give, no font or script loaded from another
site. Positions are removed from photos before they are sent, and account identifiers from the files you
share. See [docs/PRIVACY.md](docs/PRIVACY.md).

## Try the current state

Docker is the only requirement.

```bash
git clone https://github.com/WorldOfGZ/slicebook && cd slicebook
docker compose -f compose.yaml -f compose.dev.yaml up --build
```

Then open <http://localhost:8020>. The first page asks for a setup code, which proves that the server
is yours. It is in the container logs, and this command shows it again:

```bash
docker exec slicebook python -m slicebook setup-code
```

Slicebook works on a home network as is, or behind the proxy or tunnel of your choice. Everything
else is configured in the interface.

To bring existing folders in, copy them into `library/_import`, then open Settings > Import.

To share projects with people outside of your network, your proxy or tunnel only needs to let `/s/*`
through without its own sign-in. Everything else can stay behind it. Give its address in Settings >
Server, so that links made at home lead there.

If you are locked out, this command gives you a link to choose a new password. Add
`--two-step-off` if you also lost your phone:

```bash
docker exec slicebook python -m slicebook new-password <username>
```

To back up an instance, stop it and copy the whole `data` folder: the database is of little use
without `secret.key`. Your files are in the `library` folder.

Before an update that changes the database, Slicebook keeps a small compressed copy of it in
`data/backups` (the last 3, for 30 days). To go back to one: stop the container, delete
`data/slicebook.db-wal` and `data/slicebook.db-shm`, and unpack the copy over `data/slicebook.db`:

```bash
gunzip -c data/backups/slicebook-<date>.db.gz > data/slicebook.db
```

Then start the version of Slicebook that made it, or a newer one that has the fix.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, [docs/adr/](docs/adr/README.md) the choices
behind the project.

## Licence

[AGPL-3.0](LICENSE). The interface uses the [Archivo](https://github.com/Omnibus-Type/Archivo)
font, under the SIL Open Font License, and the word lists of
[zxcvbn-ts](https://github.com/zxcvbn-ts/zxcvbn), whose notices are in
`frontend/public/licenses/`, with those of markdown-it, DOMPurify,
three.js, three-mesh-bvh, meshoptimizer and fflate.
