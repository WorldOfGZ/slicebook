# 0005 - Built-in integrations, switched on in the interface

Accepted, 2026-12-21

## Context

Printers, filament and cost come from other tools. The application may face the internet and
serve several users.

## Decision

Integrations ship in the repository and in the image. Each lives in
`backend/slicebook/integrations/<id>/` with a manifest, a settings schema, its code, its language
files and its tests. An administrator switches it on in the settings, without a restart. Nothing
is installed from outside.

## Consequences

- Third-party code never runs in the server without going through review and CI.
- A failing integration is isolated: its status is shown, and the rest keeps working.
- An integration only reaches the database through the core services, and never the public
  routes under `/s/`.
- The image contains the dependencies of every integration. They are only imported when used.

## Alternatives

- **An external plugin registry**, as HACS does for Home Assistant: possible later, the module
  contract allows it, but unverified code in an exposed application is not acceptable now.
