# Slicebook

A self-hosted manager for your 3D printing projects. It keeps the files that matter, every version of them, and what
you need to print them again months later.

> **Early development.** Everything below works, and there is no release yet:
> [build the image yourself](docs/install.md#build-the-image-yourself) to try it.

## What it does

- **Projects** gather source files, meshes, sliced plates, notes, photos and links.
- **Versions** are never overwritten. Two of them are compared on the object itself: what was added, what was removed.
- **Your folders stay yours.** The library is a plain tree of named files, readable without Slicebook. Folders that you
  already have are imported, and a project leaves as a zip.
- **Share** a project or a version with a link that you can withdraw. Visitors need no account.
- **Open a file in your slicer** in one click, from a computer.
- **Write down a print** when it is worth it: result, spool, cost, photo. Nothing is recorded behind your back.
- **Connect**, if you want to, Klipper printers and Spoolman. Bambu Lab comes next.

It works on a phone, a tablet and a computer, in English and French.

## Private by design

No telemetry, no account elsewhere, no e-mail address to give, no font or script loaded from another site. Positions are
removed from photos before they are sent, and account identifiers from the files you share. [Privacy](docs/PRIVACY.md)
lists every piece of data, why it is there, and for how long.

## Install

Docker is the only requirement. With [compose.yaml](compose.yaml) in a folder of its own:

```bash
docker compose up -d
docker exec slicebook python -m slicebook setup-code
```

Then open <http://localhost:8020> and give the code. [Install](docs/install.md) says the rest, and
[Your first project](docs/first-project.md) goes from there to a link that you can send.

Slicebook works on a home network as is, or behind the [proxy or tunnel](docs/proxy.md) of your choice. Everything else is
set in the interface.

## Documentation

[All the pages](docs/README.md): [updating](docs/update.md), [backing up](docs/backup.md), [sharing](docs/sharing.md),
[integrations](docs/integrations.md), the [API](docs/api.md), [troubleshooting](docs/troubleshooting.md).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, [docs/dev/integrations.md](docs/dev/integrations.md) how to write an
integration, and [docs/adr/](docs/adr/README.md) the choices behind the project.

## Licence

[AGPL-3.0](LICENSE). The interface uses the [Archivo](https://github.com/Omnibus-Type/Archivo)
font, under the SIL Open Font License, and the word lists of
[zxcvbn-ts](https://github.com/zxcvbn-ts/zxcvbn), whose notices are in
`frontend/public/licenses/`, with those of markdown-it, DOMPurify,
three.js, three-mesh-bvh, meshoptimizer and fflate.
