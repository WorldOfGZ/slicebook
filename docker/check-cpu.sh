#!/bin/sh
# Check that an amd64 image runs on an x86-64 CPU without x86-64-v2 (no SSE4.2, no POPCNT),
# such as the generic "kvm64" of Proxmox virtual machines. Some prebuilt Python packages do not.
#
#   sh docker/check-cpu.sh slicebook:e2e
set -eu

IMAGE="${1:?usage: check-cpu.sh <image>}"

MSYS_NO_PATHCONV=1 docker run --rm --user root --entrypoint sh -e DEBIAN_FRONTEND=noninteractive \
  -e SLICEBOOK_DATA_DIR=/tmp/data "$IMAGE" -c '
set -eu
apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends qemu-user >/dev/null 2>&1
echo "Starting the application on an emulated kvm64 CPU..."
qemu-x86_64 -cpu kvm64 "$(readlink -f /venv/bin/python)" - <<"PYTHON"
import sys

sys.path[:0] = ["/app", *__import__("glob").glob("/venv/lib/python3*/site-packages")]

import asyncio

from slicebook.core import crypto
from slicebook.main import create_app
from slicebook.services import passwords


async def main() -> None:
    """Migrate the database and answer one request, without a real server."""
    app = create_app()
    sent = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    async with app.router.lifespan_context(app):
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
            "scheme": "http", "path": "/api/v1/health", "raw_path": b"/api/v1/health",
            "query_string": b"", "root_path": "", "headers": [], "client": None, "server": None,
        }
        await app(scope, receive, send)
    assert sent[0]["status"] == 200, sent


asyncio.run(main())
import uvloop, httptools, watchfiles, websockets.speedups  # noqa: E401 - compiled server parts
assert passwords.matches("correct horse battery", passwords.hash_password("correct horse battery"))
assert crypto.decrypt(crypto.encrypt("secret")) == "secret"
print("CPU compatibility: OK")
PYTHON
'
