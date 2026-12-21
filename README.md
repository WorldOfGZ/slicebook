# Slicebook

A self-hosted manager for your 3D printing projects. It keeps the files that matter, every
version of them, and what you need to print them again months later.

> **Early development.** The foundations are in place: the container starts and answers. Accounts,
> projects and files come next. There is no release yet.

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

No telemetry, no account elsewhere, no font or script loaded from another site. Positions are
removed from photos, and account identifiers from the files you share. See
[docs/PRIVACY.md](docs/PRIVACY.md).

## Try the current state

Docker is the only requirement.

```bash
git clone https://github.com/WorldOfGZ/slicebook && cd slicebook
docker compose -f compose.yaml -f compose.dev.yaml up --build
```

Then open <http://localhost:8020>. Slicebook works on a home network as is, or behind the proxy or
tunnel of your choice. Everything else will be configured in the interface.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, [docs/adr/](docs/adr/README.md) the choices
behind the project.

## Licence

[AGPL-3.0](LICENSE). The interface uses the [Archivo](https://github.com/Omnibus-Type/Archivo)
font, under the SIL Open Font License.
