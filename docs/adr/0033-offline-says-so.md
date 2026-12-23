# 0033 - Offline, Slicebook says so and shows nothing old

Accepted, 2026-12-23. Follows [ADR 0011](0011-privacy-by-design.md).

## Context

Slicebook works well on a phone, and people want it there as an application: an icon, a window of its own, no address bar. Such an
application is opened anywhere, also where the server cannot be reached: away from home without a VPN, or while the container
restarts. An installed application then shows the error page of the browser, without a way to try again.

Applications often keep a copy of what they showed, to go on without a network. Here, that copy would be wrong at the worst moment: what
is left on a spool, the good version of a file, a print that was corrected from another device.

## Decision

- **Offline, a page says it, and nothing else.** No project, file, picture or name is ever kept on the device to be shown later.
- **The same page covers one that is open** as soon as the server does not answer. The page stays under it: what someone was typing or
  sending goes on when the server is back. If nobody was in the middle of something, the page is asked again from the server.
- **The server is asked, not the device.** A phone says that it is online when it has any network. Only `/api/v1/health` tells whether
  Slicebook answers, when a request is lost, when the page comes back in sight, and every 5 seconds until it does. It takes two
  failures, half a second apart: a phone that changes networks is not offline, nor is a page that someone leaves.
- What a proxy says for a server that is not there (502, 503, 504, and the numbers of Cloudflare) counts as no answer.
- **A script of the browser** (a service worker, `frontend/offline/sw.js`) gives the page when nothing answers, after 8 seconds at most. It
  keeps the page and its own scripts, styles, fonts and texts, about half a megabyte. It never touches `/api/` nor `/s/`: visitors
  of a public link keep nothing.
- **HTTPS is not required.** Browsers only allow installing and this script over HTTPS. Over plain HTTP nothing changes, except that
  open pages are covered in the same way. The settings say what the browser at hand can do.

## Consequences

- Nothing can be read without the server, not even the project that was on screen a minute ago. This is what was asked for.
- After an update, the device keeps the new page at the next visit. The page before stays complete until then.
- An installed application on an iPhone has its own storage: people sign in there once more.
- Notifications are left out. They would go through Google, Apple or Mozilla, which is another decision.

## Alternatives

- **Keep the last pages, with their date**: people read the content before the date, and a copy of the library would stay on each
  device after signing out.
- **Keep the whole application and let it start offline**: more to keep, for the same page in the end.
- **Trust what the device says of its network**: it is wrong away from home, which is the usual case.
