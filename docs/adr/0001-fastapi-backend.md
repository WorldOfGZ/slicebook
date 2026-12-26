# 0001 - FastAPI backend in Python

Accepted, 2026-12-21. Two things that it expected went otherwise: printers that run Moonraker are asked every few seconds, without a WebSocket
([ADR 0021](0021-printers-are-read.md)), and browsers read the geometry of objects, without trimesh ([ADR 0016](0016-browser-draws.md)).

## Context

The server reads 3D files, extracts metadata, follows printers in real time (WebSocket for
Moonraker, MQTT for Bambu Lab) and exposes an API that the interface and scripts share.

## Decision

Python 3.15 with FastAPI and Pydantic v2. Blocking work (database, files) runs in ordinary `def`
routes, which FastAPI moves to a thread pool. Parsing of untrusted 3D files runs in a separate,
limited process.

## Consequences

- The OpenAPI description comes from the code, and the frontend's types are generated from it.
- One process serves everything, so in-memory state (events, schedules) needs no broker. It also
  means one server process only.
- MyAstroShine and MyAstroShot use the same stack: patterns and fixes carry over.

## Alternatives

- **Flask**, used by MyAstroBoard: synchronous, no native OpenAPI.
- **Go or Rust**: smaller image, but the mature 3D libraries (trimesh) are in Python.
