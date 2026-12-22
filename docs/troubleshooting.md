# Troubleshooting

Start with the logs. They hold no address, no username and no file name, so that you can show them to someone:

```bash
docker logs --tail 50 slicebook
```

Their times are in UTC, like everything that the server keeps. The interface shows dates in the time zone of your browser.

## It does not start

| In the logs | What to do |
| --- | --- |
| `/library is not writable by 1000:1000` | `PUID` and `PGID` in `compose.yaml` must be allowed to write there. Change them, or the owner of the folder: `sudo chown -R 1000:1000 library`. On a Synology, [the group counts](install.md#on-a-synology-nas) |
| `/data is not writable` | The same, with `data` |
| `Bind mount failed`, `does not exist` | The folders must exist first, on a Synology above all: `mkdir -p data library` next to `compose.yaml` |
| `PUID=0 would run the application as root, which is refused` | Give the number of an ordinary user |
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
| Everyone was signed out | `secret.key` is not in `data` any more. The logs say it. Put it back from your [backup](backup.md) |

## Files

| Message | What to do |
| --- | --- |
| The server cannot reach the library | The disk or the network share is not mounted, or not writable. Nothing is lost: mount it, and go on |
| This file is not in the library any more | It was moved or renamed by hand. Put it back at the same place, or restore it from a backup |
| The content does not match the extension | The file was cut short, or is something else. Export it again |
| This file is larger than the limit | **Largest file accepted**, in **Settings > Server** |
| There is not enough room left | Free some room on both disks: `data` holds the files that are being sent. **Empty the trash** gives back what was deleted |

## Objects

| What happens | What to do |
| --- | --- |
| This object cannot be shown here | The browser has no three-dimensional graphics (WebGL), or they are switched off. The file is intact |
| A large object takes long to open | Only the first time: a light copy is then kept. Open it once from a computer |
| A 3MF shows its colours, then turns white | Only its preview has them: the program that made it did not write them with the shape. Export it again with its colours. In SolidWorks: File > Save As, the 3MF type, Options, then "Include appearances" and "Include materials". A slicer would show it white too. **Colour** gives it a single one |
| A G-code shows pictures and not an object | It holds movements and not a shape. Add the mesh next to it |

## Public links

| What happens | What to do |
| --- | --- |
| The link starts with `http://192.168...` | Give the **Public address** in **Settings > Server**, then create a new link |
| Visitors are asked to sign in by my proxy | It must let `/s/*` through: [Your own sign-in in front](proxy.md#your-own-sign-in-in-front) |
| A link worked, and does not any more | It has ended, was withdrawn, served as many times as it could, or who made it lost the project. **Settings > Public links** says which |

## Integrations and printers

[When it does not work](integrations.md#when-it-does-not-work) explains each message.

## Something else

A question? [Ask it in the discussions](https://github.com/WorldOfGZ/slicebook/discussions/new?category=q-a).

Something that does not work? [Tell us](https://github.com/WorldOfGZ/slicebook/issues/new/choose), with the version (**Settings > Server**) and the
logs. Leave out public links, tokens and personal files. A security problem goes through a
[private report](../SECURITY.md) instead.
