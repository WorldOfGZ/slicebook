# 0019 - Large objects are shown from light copies

Accepted, 2026-12-22

## Context

A project of a slicer is easily 50 MB: millions of triangles, far more than a screen can show. A phone
spent ten seconds on the network, then ran out of memory. Even on a computer, the graphics card drew
hundreds of millions of triangles for a picture that does not move.

[ADR 0016](0016-browser-draws.md) leaves geometry to browsers, because a home server has no graphics
card and should not parse files that anyone can forge.

## Decision

- The first browser that opens a large object, over 2 MB or 150 000 triangles, makes a **light copy** of
  it, shows it, and sends it to the server if its user may change the project. The other plates of the
  file follow, except from a phone.
- The surface moves by 0.05 mm at most, a quarter of a layer, or less on a small object. A plate of 3.2
  million triangles becomes 70 000, and 32 MB become 0.4.
- Everybody then gets the copy: the interface on any device, and the visitors of public links, for whom
  looking at an object no longer means receiving the file.
- **Downloads, exports and comparisons always use the file itself.** The copy is only for the eye.
- The work is done by meshoptimizer, a compiled program (WebAssembly), in the worker that reads files.
  The content security policy only lets that script compile programs, not the pages nor other scripts.
- The format is ours, a few arrays in a compressed file. The server checks that every number is where it
  should be and refers to something that exists, within limits, then writes it again. It never uses it.

## Consequences

- The first opening of a large file still costs its download. The page shows its picture and how far it
  is meanwhile, reads it piece after piece, and so works on a phone too.
- Copies are in `/data/pictures` with the pictures, a few hundred kilobytes for each plate. They go with
  the version, and can be deleted at any time: they are made again.
- An editor could send the copy of another object. They can already send another file.
- A browser that refuses WebAssembly shows the file itself, as before.

## Alternatives

- **Making copies on the server**: a parser of forged files and minutes of work on a small machine.
- **A cache on each device**: the first visit stays as slow, for each person and each device, and files
  would stay on the disk of a shared computer.
- **Fewer triangles by joining those of a grid**: ten times less code, but edges and colours get rough.
