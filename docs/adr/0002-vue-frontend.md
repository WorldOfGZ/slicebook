# 0002 - Vue 3 frontend with TypeScript and Vite

Accepted, 2026-12-21

## Context

The interface is used on a phone next to the printer and on a computer to manage files. It needs
a 3D viewer, several languages, and panels that integrations add.

## Decision

Vue 3 (script setup), strict TypeScript, Vite, Vue Router, Pinia and vue-i18n. Behaviour of
complex controls (dialog, popover, switch) comes from Reka UI, which has no appearance. All
styling is ours, in plain CSS built on the tokens of `frontend/src/styles/tokens.css`.

## Consequences

- No ready-made look: every component is written here, once, and shown in `/dev/ui`.
- Changing the visual direction means editing one file of tokens.
- Integration panels are loaded on demand, only when the integration is on.

## Alternatives

- **React**, used by MyAstroShine and MyAstroShot: equally suitable, but Vue's templates and
  i18n were preferred.
- **A component library** (Vuetify, PrimeVue): faster at first, but it imposes its look.
