<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.webp">
  <img src="docs/images/banner.webp" alt="slicebook: your 3D printing projects, organized, on track and ready to make again. A bracket and all it takes: a ball joint, inserts and screws above it.">
</picture>

[![Website](https://img.shields.io/badge/website-slicebook.eu-blue?labelColor=2a2f32&color=f2b71c)](https://slicebook.eu)
[![Release](https://img.shields.io/github/v/release/WorldOfGZ/slicebook?labelColor=2a2f32&color=f2b71c)](https://github.com/WorldOfGZ/slicebook/releases)
[![CI](https://github.com/WorldOfGZ/slicebook/actions/workflows/ci.yml/badge.svg)](https://github.com/WorldOfGZ/slicebook/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-read-blue?labelColor=2a2f32&color=f2b71c)](docs/README.md)
[![Licence: AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0--or--later-blue?labelColor=2a2f32&color=f2b71c)](LICENSE)
[![Sponsor](https://img.shields.io/badge/sponsor-WorldOfGZ-blue?logo=githubsponsors&labelColor=2a2f32&color=f2b71c)](https://github.com/sponsors/WorldOfGZ)
[![Ko-fi](https://img.shields.io/badge/ko--fi-gloup-blue?logo=kofi&labelColor=2a2f32&color=f2b71c)](https://ko-fi.com/gloup)

A self-hosted home for your 3D printing projects. A project is more than its files: it is also the parts to print, the
screws to buy, the versions that did not work and the settings that did. Slicebook keeps all of it together, says what is
done and what is left, and has everything ready on the day you need another one.

[A film of 45 seconds](https://slicebook.eu/#film) follows a project from its first file to the day it is made again.

## What it does

### Gather the whole project

- Source files, meshes, sliced plates, notes, photos, links and documents, in **plain folders that stay yours**, readable
  without Slicebook. Folders that you already have are imported, and a project leaves as a zip.
- **Every version is kept.** Two of them are compared on the object itself: what was added, what was removed.
- A file opens in your slicer in one click, from a computer. OrcaSlicer and PrusaSlicer can send back what they have
  sliced.

### Know what it takes

- **A parts list**: what to print, and the screws, inserts and magnets to buy. These supplies are shared by all your
  projects, with their price and their shop.
- **What it costs**: filament, power, wear, your time and the failed prints, and a selling price if you want one.

### Follow the build

- **A build sheet to tick**, for one object or for ten: what is printed, what is left, what is still to buy. On screen, or
  on paper with the screws at their real size.
- **What to print next**, for all projects, with the filament that it takes and the spool that will run out.
- **A print journal**, when it is worth it: result, spool, cost, photo. Nothing is recorded behind your back.
- Bambu Lab and Klipper printers at work, and your spools in Spoolman, if you connect them. Slicebook only reads them.

### Make it again, or pass it on

- The good version, the spool and the settings that worked, in one window. **A label on the box** opens it from a phone.
- **A link** that you can withdraw shows a project to someone who has no account.

It works on a phone, a tablet and a computer, in English and French. On [slicebook.eu](https://slicebook.eu) you can turn an
object around and see its versions, and [the documentation](docs/README.md) shows the rest.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/sheet-dark.webp">
  <img src="docs/images/sheet.webp" alt="The build sheet of a project: the parts to print with their time, the screws and inserts to buy with their price, and boxes to tick.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/comparison-dark.webp">
  <img src="docs/images/comparison.webp" alt="The page of a project, where version 3 of a bracket is compared with version 2: what was added is red, what was removed is a red ghost.">
</picture>

## Private by design

No telemetry, no account elsewhere, no e-mail address to give, no font or script loaded from another site. Positions are
removed from photos before they are sent, and account identifiers from the files you share. [Privacy](docs/PRIVACY.md)
lists every piece of data, why it is there, and for how long.

## Install

Docker is the only requirement.

```bash
# A folder of its own, with the two that Slicebook uses, and the file that describes the container
mkdir slicebook && cd slicebook
mkdir data && mkdir library
curl -O https://raw.githubusercontent.com/WorldOfGZ/slicebook/main/compose.yaml

# Download Slicebook and start it
docker compose up -d

# Show the setup code: the first page asks for it, to make sure that the server is yours
docker exec slicebook python -m slicebook setup-code
```

Then open <http://localhost:8020>, give the code, and create your account. [Install](docs/install.md) says the rest,
on a [Synology NAS](docs/install.md#on-a-synology-nas) too, and [Your first project](docs/first-project.md) goes from
there to a link that you can send.

Slicebook works on a home network as is, or behind the [proxy or tunnel](docs/proxy.md) of your choice. Everything else is
set in the interface.

It is young: versions start with 0 until it has been used enough to be called stable. The [roadmap](ROADMAP.md) says what is
done and what comes next. Keep a [backup](docs/backup.md), and read what changed before an [update](docs/update.md).

## Documentation

[All the pages](docs/README.md): [questions](docs/questions.md), [updating](docs/update.md), [backing up](docs/backup.md),
[sharing](docs/sharing.md), [integrations](docs/integrations.md), the [API](docs/api.md), [troubleshooting](docs/troubleshooting.md), every
[message](docs/messages.md), and every [setting, limit and format](docs/reference.md).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, [docs/dev/integrations.md](docs/dev/integrations.md) how to write an
integration, and [docs/adr/](docs/adr/README.md) the choices behind the project.

## Support the project

If Slicebook is useful to you, you can support it on [GitHub Sponsors](https://github.com/sponsors/WorldOfGZ) or
[Ko-fi](https://ko-fi.com/gloup). Talking about it, or [reporting what does not work](https://github.com/WorldOfGZ/slicebook/issues/new/choose), helps
as much.

## Licence

[AGPL-3.0](LICENSE). The interface uses the [Archivo](https://github.com/Omnibus-Type/Archivo)
font, under the SIL Open Font License, and the word lists of
[zxcvbn-ts](https://github.com/zxcvbn-ts/zxcvbn), whose notices are in
`frontend/public/licenses/`, with those of markdown-it, DOMPurify,
three.js, three-mesh-bvh, meshoptimizer and fflate.
