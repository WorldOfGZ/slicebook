# API

Everything the interface does goes through the API, so a script can do it too. It lives under `/api/v1`, and
[openapi.json](openapi.json) describes every route: open it in an editor for OpenAPI, or make a client from it. Slicebook
does not serve a page for it, which would load scripts from another site.

## Get a token

In **Settings > API tokens**, choose **New token**:

- **Rights**: **Read only**, **Read and write**, or **Administration**. A token never has more rights than you. **Send files from a
  slicer** is for [slicers](projects.md#send-from-a-slicer), and opens none of the routes below.
- **Reaches**: your whole account, or a single project. Take the smallest that does the work.
- **Valid for**: it stops by itself.

It is shown once. Send it with every request:

```bash
curl -H "Authorization: Bearer sb_..." http://192.168.1.20:8020/api/v1/projects
```

A token cannot change accounts, invite people, choose passwords nor make other tokens, whatever its rights: that
takes a browser.

## Send a file

Files go in three steps: announce the size, send the pieces, then turn the whole into a version. This script only
needs Python. It makes the project if it does not exist, and adds a version if the project knows the name of the file.

```python
"""Usage: SLICEBOOK_TOKEN=sb_... python send.py http://192.168.1.20:8020 "Desk lamp" arm.stl"""

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

address, title, path = sys.argv[1].rstrip("/"), sys.argv[2], Path(sys.argv[3])
PIECE = 8 * 1024 * 1024


def call(method, route, body=None):
    raw = isinstance(body, bytes)
    request = Request(
        f"{address}/api/v1{route}",
        data=body if raw or body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['SLICEBOOK_TOKEN']}",
            "Content-Type": "application/octet-stream" if raw else "application/json",
        },
        method=method,
    )
    with urlopen(request) as answer:
        return json.load(answer)


known = [one for one in call("GET", "/projects") if one["title"] == title]
project = known[0] if known else call("POST", "/projects", {"title": title})
route = f"/projects/{project['id']}"

upload = call("POST", f"{route}/uploads", {"size": path.stat().st_size})
with path.open("rb") as content:
    while upload["received"] < upload["size"]:
        content.seek(upload["received"])
        piece = f"{route}/uploads/{upload['id']}?offset={upload['received']}"
        upload = call("PUT", piece, content.read(PIECE))

version = {"upload_id": upload["id"], "name": path.name, "comment": "Sent by a script"}
file = call("POST", f"{route}/files", version)
print(f"{file['name']}, version {file['versions'][-1]['number']}")
```

- A piece can have up to 16 MB. If a proxy answers 413, send smaller ones.
- After a lost connection, ask `GET .../uploads/{upload_id}` how much arrived, and go on from there. An upload is
  kept for a day.
- The last step can be asked twice: it adds the version once.
- With a token that reaches one project, the list of projects is refused. Use the identifier of the project, which is in
  the address of its page.
- `folder`, the name of a project in the library, is `null` unless you are an administrator.

## Read

| To get | Ask |
| --- | --- |
| The projects | `GET /projects` |
| One, with its files, versions, notes and prints | `GET /projects/{project_id}` |
| A version of a file, as it was sent | `GET /projects/{project_id}/files/{file_id}/versions/{number}/content` |
| A whole project, as a zip | `GET /projects/{project_id}/export` |
| What holds some words | `GET /search?q=lamp+arm` |
| Prints, 50 at a time | `GET /prints`, then `?before=` with the date of the last one |
| What is to be printed | `GET /planned` |
| What is left to print and to buy for a project | `GET /projects/{project_id}/sheet` |
| The supplies, with their prices and the projects that take them | `GET /articles` |
| The settings that went well with a filament | `GET /prints/settings?name=Halden+Yellow&material=PETG` |
| What the printers are doing | `GET /printers` |

Each version has its `sha256`, to check what you received.

## Errors

An error always has the same shape:

```json
{ "code": "too_large", "message": "Larger than the limit set for this server", "fields": [] }
```

Rely on `code`, which does not change. [Messages](messages.md) says what each one means. `message` is for people. `fields` says which values are wrong, without
repeating them.

| Status | Meaning |
| --- | --- |
| 401 | No token, or one that does not work any more |
| 403 | The token, or you, may not do this |
| 404 | It does not exist, or you cannot see it: the answer does not say which |
| 413 | Too large |
| 422 | A value is wrong |
| 429 | More than 1200 requests in a minute. `Retry-After` says how many seconds to wait |

## Changes

What exists in `/api/v1` keeps working from one version to the next. New fields may appear: ignore those that you do
not know. If something had to go, it would be a breaking change in the [changelog](../CHANGELOG.md).
