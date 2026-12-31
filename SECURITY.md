# Security

## Report a vulnerability

Use [a private report on GitHub](https://github.com/WorldOfGZ/slicebook/security/advisories/new),
not a public issue. Describe what an attacker can do and how to reproduce it. Leave out real
tokens, share links and personal files.

Only the latest release receives fixes.

## Model

Slicebook is meant to be reachable from the internet, but does not require it.

- Everything needs an account, except the pages under `/s/` and the health check. The first account
  needs the setup code of the container logs.
- Passwords have 8 characters at least and are hashed with Argon2id. Whoever chooses one sees how
  strong it is, and a weak one is not refused. Two-step sign-in is available to everyone, and repeated
  failures lock a username for 15 minutes. Someone who knows a username can therefore keep it from
  signing in for a while: browsers that are signed in already are not affected.
- Sessions, tokens and links can be revoked at any time, and are only stored as fingerprints. Rights are read again when the turn of
  a request comes: someone who is sent away while a file arrives does not add it.
- A new password signs every other browser out and withdraws the links to choose one. API tokens stay, and the page says so:
  look at them after someone else had your password.
- The daily copies of the database hold no session and no one-time link. The rest comes back with an older copy,
  tokens and roles that were withdrawn since included.
- A session ends when Slicebook is closed, unless one asks to stay signed in. The key of a browser that
  stays signed in changes every day: a copy that is used after that closes the session and is written
  to the log. The password is asked again before anything that gives access to a person or a script,
  and before a copy of the database is downloaded.
  Closing is seen by the page, and not by the server, which only ends the session an hour later:
  someone who takes the cookie out of the browser within that hour can use it.
- A token never gives access to people: accounts, invitations, new passwords and two-step sign-in
  need a browser, even for an administrator. A stolen token ends with its date or when it is revoked.
- Sign-ins and changes to accounts and settings are written to a log that administrators can read.
- Nothing is loaded from another site, and the content security policy forbids it.
- The container runs as an ordinary user, without any privilege and with a read-only system.
- A project is only visible to its people and to administrators. For anyone else it does not exist, but for two things: a member sees that
  a printer works on something that Slicebook knows, without what it is nor whose, and the list of supplies says how many
  projects take an item.
  A token can be limited to one project, and then learns nothing of the others.
- Nobody can make a public link until an administrator allows it, and one button stops them all.
- Public links hold a random secret, last 30 days by default, and give copies of files without
  personal data. One that does not work answers exactly like one that never existed. It stops with the
  rights of who made it: someone who is sent away keeps no way in.
- Uploaded files are not trusted: names are rewritten, every path is checked, sizes are limited, and
  recognisable formats must match their extension. Files are always downloaded, never opened as a
  page of the site. Sliced files and photos are opened by a process of its own, with little memory,
  time and room on the disk. Notes cannot contain HTML, scripts or pictures from elsewhere.
- Printers and other servers are not trusted either. Their answers have a size, a duration and a range, and one that makes
  no sense is refused whole. The only file that the server reads in its own process is the start of the one that a Bambu Lab printer
  works on, within fixed limits.

If Slicebook is reachable from the internet, put HTTPS in front of it. If a proxy provides it, add
its address in Settings > Server: without it, every visitor seems to come from the proxy, and they
share the same limit of attempts.

## What it does not protect from

- **Someone who floods the server.** Requests, attempts, bodies and headers are limited, not the number of
  connections. On the internet, that is the work of a proxy or a tunnel.
- **A page opened inside the installed application.** A site that opens there can put a file in **To sort**, that only
  its owner sees, and that goes to no project without a click. Links of projects open in the browser instead.
- **An administrator.** They see every project, and can give themselves any account.
- **Whoever was given a file.** The number of downloads of a public link is a courtesy: a visitor who sees an
  object has received it.
- **What people write.** Notes, titles, captions and names of settings are shared as they are.

Whoever can read the `/data` volume can read everything, encryption keys included. Protect it as
you would the instance itself.
