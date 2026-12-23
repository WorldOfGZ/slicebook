# Install

Slicebook is one container. It needs [Docker](https://docs.docker.com/get-docker/) with Docker Compose, on a
64-bit machine: a PC, a server, a NAS or a Raspberry Pi. Nothing else, and no account anywhere.

## Start it

1. Make a folder, and get `compose.yaml`:

   ```bash
   # A folder of its own, with the two that Slicebook uses, and the file that describes the container
   mkdir slicebook && cd slicebook
   mkdir data && mkdir library
   curl -O https://raw.githubusercontent.com/WorldOfGZ/slicebook/main/compose.yaml
   ```

2. Open `compose.yaml` and check two things:

   - `PUID` and `PGID`: who owns the files on this machine. `id -u` and `id -g` tell yours.
   - `./library`: where your 3D files go. It can be another disk or a [NAS](#files-on-a-nas).

3. Start:

   ```bash
   # Download Slicebook and start it
   docker compose up -d
   ```

4. Open `http://<address of the machine>:8020`, or <http://localhost:8020> on the machine itself.

The first page asks for a **Setup code**. It proves that the server is yours, so that nobody can take it before
you. This command shows it:

```bash
# It stops working once the first account exists
docker exec slicebook python -m slicebook setup-code
```

![The first page: a setup code, a username and a password, next to a printed object](images/setup.webp)

Choose a username and a password: this first account is the administrator. There is no e-mail address to give.
Everything else is set in the interface, under **Settings**, and applies without a restart.

Next: [your first project](first-project.md).

## What is where

| Folder | What it holds | Where it can be |
| --- | --- | --- |
| `data` | The database, the key that protects its secrets, small pictures | **A local disk.** Never a network share: the database could be damaged |
| `library` | Your files, in folders with names that make sense | Anywhere, a NAS included |

Neither is deleted when the container is. To know what to copy, see [Back up](backup.md).

## Files on a NAS

Mount the share on the machine first, with the tools of your system, then give its path in `compose.yaml`:

```yaml
    volumes:
      - ./data:/data
      - /mnt/nas/slicebook:/library
```

- Keep `./data` on the machine itself.
- `PUID` and `PGID` must be allowed to write on the share.
- If the share is not mounted, Slicebook sees an empty folder. It then refuses to write or delete anything,
  says so, and goes on when the share is back.

If Slicebook runs on the NAS itself, both folders are local.

## On a Synology NAS

With Container Manager installed, and over SSH. Four things differ from any other machine.

1. The two folders must exist before the first start: DSM does not make them. As in the first step above:

   ```bash
   cd /volume1/docker
   mkdir slicebook && cd slicebook
   mkdir data && mkdir library
   curl -O https://raw.githubusercontent.com/WorldOfGZ/slicebook/main/compose.yaml
   ```

2. Slicebook must be one of your users. Shared folders have access rights of their own, which only know the users
   and the groups of the NAS. Ask who you are, and who may write in the folder:

   ```bash
   id
   sudo synoacltool -get library
   ```

   ```text
   uid=1026(me) gid=100(users) groups=100(users),101(administrators)
   [0] group:administrators:allow:rwxpdDaARWc--:fd--  (level:2)
   ```

3. `PGID` is one of your groups that may write there: the second answer shows it, with `allow:rwx`. By default, it is
   `administrators`, 101, and not `users`, 100. Slicebook only gets that group, and not your others. In `compose.yaml`:

   ```yaml
         PUID: 1026
         PGID: 101
   ```

4. Docker commands start with `sudo`, those of these pages included:

   ```bash
   sudo docker compose up -d
   sudo docker exec slicebook python -m slicebook setup-code
   ```

If the container starts again and again, `sudo docker logs slicebook` says which folder it cannot write to, and why.

## Another port

Change the first number only, for example `"9000:8020"`, then open port 9000.

## Reach it from outside

At home, plain HTTP works, on phones too. Before you open Slicebook to the Internet, or if you want to send links
to people elsewhere, put it behind HTTPS: [Proxy and HTTPS](proxy.md). Browsers also want it to
[install Slicebook as an application](projects.md#install-it-as-an-application).

## Build the image yourself

To try what is not in a release yet:

```bash
git clone https://github.com/WorldOfGZ/slicebook && cd slicebook
docker compose -f compose.yaml -f compose.dev.yaml up -d --build
```

To update, `git pull`, then the last command again.

## Remove it

`docker compose down` stops Slicebook and keeps both folders. Your files stay readable in `library`, without
Slicebook. To erase everything, delete both folders after that.
