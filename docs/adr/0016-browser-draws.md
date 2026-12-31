# 0016 - Browsers draw objects, the server reads what slicers write

Accepted, 2026-12-21. Completed by [ADR 0055](0055-files-that-say-less.md).

## Context

A library of objects needs pictures of them, on the same scale. Drawing in three dimensions needs a
graphics card, which a home server does not have. Sliced files also hold a time, a weight and a
picture, in formats that differ and that anyone can forge.

## Decision

- **The browser reads geometry**: STL, OBJ and 3MF, in a worker, with the colours of parts and those
  painted in Bambu Studio and OrcaSlicer. It draws the object, measures it, and compares two versions.
- The server also reads the preview that SolidWorks and FreeCAD put in their files, and the few words that come with it. The
  format of SolidWorks is not documented: only blocks whose checksum agrees are used, and a file that says nothing is kept
  all the same. Its shape is out of reach.
- The first time an editor opens a version, their browser also sends a picture and the size of the
  object. The picture is drawn without perspective, with a known scale. A new colour makes a new one.
- **The server reads sliced files** in the background, one at a time, in a process of its own with
  little memory and little time. A file made to exhaust it only loses its details.
- What was read is kept with the version and written in `_slicebook.json`. The pictures are in
  `/data/pictures`, always written again by the server before they are kept.
- A sliced file is tied to the versions it was made from by people. The names found in the file are
  only a suggestion.

## Consequences

- A file sent through the API has no picture until someone opens its project.
- The size and the volume of an object are what a browser of an editor said. Nothing relies on them.
- Two versions of an object have most of their triangles in common. Those are recognised first, whatever their order, and
  only the others take a closer look. When all are there, the shape is the same.
- Added and removed surfaces are found by comparing each version with the other, and volumes by
  sending rays through both. It takes a few seconds, and the volumes are accurate to about 1 %. The
  number of pieces is bounded, the page shows how far the work is, and starts another worker when the
  first one gives no news: phones stop them without a word.
- A project of a slicer easily holds a hundred megabytes of text once unpacked. It is read straight
  from its bytes, and only for the objects of the plate on screen. The last files and the last objects
  stay in the memory of the page, never on the disk of the device.
- In a 3MF as on a printer, Z goes up. A CAD program where Y does writes objects that stand on their side, and nothing in
  the file says so: people choose the side that is down, one of six. The server keeps its number and the browser turns
  what it has read, so that files and light copies stay in the axes of the file. Each version has its side, because the next
  one may be exported the right way up: they are compared as they lie.
- three.js, three-mesh-bvh and fflate only load on the page of an object.
- Some browsers have no graphics card and draw with the processor, as those of the tests on GitHub do. The
  light around an object is nine numbers in the shader, not a picture of a room that takes seconds to prepare,
  and the picture for the library is drawn one light at a time, so that the page keeps answering.

## Alternatives

- **Drawing on the server** with a software renderer: heavy image, slow, and one more parser exposed.
- **Boolean operations** to compare: exact, but 20 to 70 seconds, and they fail on imperfect meshes.
