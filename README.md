<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.webp">
  <img src="docs/images/banner.webp" alt="slicebook: your 3D printing projects, and every version of them. Three versions of a bracket stand side by side.">
</picture>

[![Website](https://img.shields.io/badge/website-slicebook.eu-blue?labelColor=2a2f32&color=f2b71c)](https://slicebook.eu)
[![Release](https://img.shields.io/github/v/release/WorldOfGZ/slicebook?labelColor=2a2f32&color=f2b71c)](https://github.com/WorldOfGZ/slicebook/releases)
[![CI](https://github.com/WorldOfGZ/slicebook/actions/workflows/ci.yml/badge.svg)](https://github.com/WorldOfGZ/slicebook/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-read-blue?labelColor=2a2f32&color=f2b71c)](docs/README.md)
[![Licence: AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0--or--later-blue?labelColor=2a2f32&color=f2b71c)](LICENSE)
[![Sponsor](https://img.shields.io/badge/sponsor-WorldOfGZ-blue?logo=githubsponsors&labelColor=2a2f32&color=f2b71c)](https://github.com/sponsors/WorldOfGZ)
[![Ko-fi](https://img.shields.io/badge/ko--fi-gloup-blue?logo=kofi&labelColor=2a2f32&color=f2b71c)](https://ko-fi.com/gloup)

A self-hosted manager for your 3D printing projects. It keeps the files that matter, every version of them, and what
you need to print them again months later.

## What it does

- **Projects** gather source files, meshes, sliced plates, notes, photos and links.
- **Versions** are never overwritten. Two of them are compared on the object itself: what was added, what was removed.
- **Your folders stay yours.** The library is a plain tree of named files, readable without Slicebook. Folders that you
  already have are imported, and a project leaves as a zip.
- **Share** a project or a version with a link that you can withdraw. Visitors need no account.
- **Open a file in your slicer** in one click, from a computer. OrcaSlicer and PrusaSlicer can send back what they have
  sliced.
- **Write down a print** when it is worth it: result, spool, cost, photo. Nothing is recorded behind your back.
- **Connect**, if you want to, Bambu Lab and Klipper printers, and Spoolman.

It works on a phone, a tablet and a computer, in English and French. [A film of 35 seconds](https://slicebook.eu/#film)
shows it at work, and [slicebook.eu](https://slicebook.eu) lets you compare the versions of an object.
[The documentation](docs/README.md) shows the rest.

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
