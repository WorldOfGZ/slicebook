# 0024 - The logs are made to be shown

Accepted, 2026-12-23

## Context

Someone who hosts an application at home is alone with it. When something fails, they have to find the logs of a
container, from a NAS that hides them, and then wonder whether these can go in a public report. What fails in a page
leaves no trace at all: only the person in front of it sees it, and often as a message that explains nothing.

## Decision

- **Everything in the logs can be shown to anyone.** No address, no username, no title, no file name, no secret: this is
  settled when a line is written, and not when it is exported. There is nothing to clean, so nothing to forget.
- **An error gives its kind, its code and its way through the program, not its message**, which holds the name of a file
  more often than not (`core/traces.py`). The exception is the few kinds whose message can only speak of the program.
- **Two places, the same lines**: the output of the container, for when nothing starts, and two files of 1 MB in
  `/data/logs`, which administrators read in the interface. The setup code only goes to the first one.
- **Lines go after 14 days**, or sooner to make room. An administrator empties them at any time, which the activity log
  remembers.
- **Four levels**, chosen in the interface and applied at once: errors, warnings, what was changed or refused, and
  everything. The libraries never go below the third one: their details are full of names.
- **Pages report their own errors** to the server that they come from, for people who are signed in. The server takes out what the
  message quotes, keeps the kind of page and not which one, and limits how many it takes. Public pages report nothing.
- **The export is a text that is seen before it goes anywhere.** It says what someone who helps asks first: versions,
  system, free room. The button that opens the form of GitHub only gives the version.
- **In English in every language**, like the changelog: a line is there to be read by someone else, or searched for.

## Consequences

- Code gives `exc_info` to the logger, and never the text of an exception. Tests make errors about files whose name must
  not come out.
- Some problems will need a question to the person, because the logs are silent on purpose: which file, which browser.
- The activity log stays apart: it is about people, holds names and addresses, and is never exported with the logs.
- The disk is written to when something changes, and not each time something is read: a NAS can still go to sleep.

## Alternatives

- **In the database**: what fails is often the database, and every line would wait for its turn to write.
- **A service that collects errors**, as many applications have: a call that nobody chose (ADR 0011).
- **Cleaning at export**: one name that gets through is enough, and the logs of the container would still hold it.
- **Reading the logs of Docker from the interface**: it would take the control of the whole machine.
