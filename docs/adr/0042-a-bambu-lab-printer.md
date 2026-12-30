# 0042 - A Bambu Lab printer is asked for its state, and recognised by its pictures

Accepted, 2026-12-25. Completes [ADR 0021](0021-printers-are-read.md) and [ADR 0028](0028-spools-are-read.md). Completed by
[ADR 0050](0050-what-comes-from-outside-is-bounded.md).

## Context

Printers of Bambu Lab do not speak HTTP. On the home network they report what changes over MQTT, and hold their files behind FTPS.
Both open with the access code of the printer. What follows was read on an A1 mini with the firmware 01.09, without LAN mode, without
developer mode and without an AMS, during three prints:

- By itself, the printer only says what changes. Its whole state has to be asked, with a message called `pushall`.
- It has no history. It shows the last print until the next one, without saying when it ended.
- Bambu Studio does not send the project. It sends another 3MF, with the G-code and without the objects, often under a name that says
  nothing: a project saved as `Cube.3mf` arrives as `Cube`. The pictures that the slicer drew of each plate are in both, byte for byte.
- Its certificate is signed by Bambu Lab, and holds its serial number.
- Files are read slowly, about 100 KB a second, and only from their first byte.

## Decision

- **One message is sent, always the same.** `pushall` asks for the state, once for each connection. It moves nothing and changes
  nothing. The code that talks to the printer (`integrations/bambulab/link.py`) has no way to send another one, nor to write a file.
  This is the only exception to "nothing is ever sent to a printer".
- **Slicebook asks for the address and the access code, nothing else.** The serial number comes from the certificate. No account of
  Bambu Lab, no cloud, and the application on the phone keeps working since LAN mode can stay off.
- **The code is only given to one printer.** Its certificate is checked against those that Bambu Studio carries, before anything is sent.
  Then its serial number has to be the one of the printer that took the code the first time. A certificate alone would let any printer
  of Bambu Lab ask for the code, or whoever took the key out of one. So the code stays when the address changes, where other secrets are
  forgotten: a box gives addresses as it likes. Typing the code again gives it to the printer that answers then.
- **Of the serial number, a fingerprint is kept**, made with the key of the instance. The number itself leads to who bought the printer.
- **The connection stays open between two looks.** The printer says things once: with a connection for each look, a print that ends in
  between would be missed. There is no thread for it. Each look reads what came since, in its order.
- **A print is recognised by the pictures of its plate.** Slicebook keeps the checksum and the size of the picture of each plate and of
  the one from above, and compares them with those of the file on the printer. The same G-code leaves no doubt, and comes first. The
  same pictures are only probable, and the interface says so. Then comes the name, as for any printer. When several projects have the same
  pictures, the name decides between them, or else nothing is said.
- **Only the start of a file is read**, up to 2 MB: the pictures come first, then the weight and the colours at the top of the G-code.
- **What ended while nobody looked has no date.** The home page proposes it, says that the date is not known, and the window opens on the
  field to fill in. It is not in **Fill in from the printer**, where nothing would tell it from a print that is written down already.
- No dependency is added. MQTT needs five kinds of messages here, and FTPS is in the standard library but for its first step.

## Consequences

- The 3MF that are already there are read again after the update, for their pictures.
- A project that is sliced again with the same objects at the same place gives the same pictures, whatever its settings: this is the
  right project, and maybe not the right version. A plate that is moved, or painted otherwise, gives others.
- If a file is prepared on a computer and never sent to Slicebook as it was printed, only its name may still tell.
- A print that is stopped counts the filament of its layers, in proportion. The printer does not weigh what it lays down.
- An AMS is not read: nothing is said of the spools that it holds. Other models should work, and were not tried.
- The first connection is trusted, as nothing says yet which printer is the right one. After a change of its main board, the code has to be
  typed again.
- If Bambu Lab closes these two doors with a firmware, its printers go back to being named in the journal by hand.

## Alternatives

- **Comparing the settings as well**: they are the same in both files too, but they change with a click that changes nothing in what is
  printed. They would only make a match rarer.
- **The cloud of Bambu Lab**: it has a history, and wants the account of the user.
- **Reading the whole file**: minutes for a large one, while it prints, for a content that no project holds.
- **A library for MQTT**: a thread and a dependency, for a single subject to read.
- **Asking for the whole state at each look**: Bambu Lab advises against it for its small printers, which have little power.
