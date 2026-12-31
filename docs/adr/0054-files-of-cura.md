# 0054 - The settings of Cura are worked out, and what its G-code leaves out stays unknown

Accepted, 2026-12-31. Completes [ADR 0030](0030-settings-of-prints.md) and [ADR 0053](0053-done-by-hand.md).

## Context

Cura is one of the most used slicers, and Slicebook only read the time and the height of the layers in its G-code. Its files say more, but
none of them says it as the other slicers do:

- **A G-code** ends with what was changed from the profile, and with nothing else. The value of any other setting is only known to the Cura that
  made it.
- **A project** (`.3mf`) does not hold the values either. It holds what they come from: up to seven lists for the printer, seven for each
  extruder, and the definition of the printer, where most of the 750 settings are formulas over others.
- **A `.ufp`**, the format of the UltiMaker printers, holds the G-code, a picture, the materials and the value of every setting.

## Decision

- **The three files become the same thing**: settings with the names of Cura, in the form that the other slicers have. What shows them, compares them
  and looks for names did not have to learn a third way.
- **The formulas of a project are worked out by Slicebook, and never run.** They are small expressions of Python, and a project comes from anyone.
  They are read as a tree, in which only numbers, words, lists, comparisons and a few named functions have a meaning. Anything else is
  unknown. The number of values, the size of a formula and the depth of the tree have a limit.
- **The order in which the lists are read is the one of Cura**, with its two exceptions: settings that are always those of another extruder, and those
  that the printer decides for all of them.
- **A G-code of Cura is said to be partial.** What it does not have is shown as unknown. Supports that are printed count as turned on, without their
  kind. Two such files are compared by what each one changed, and the other one has it "as the profile". A partial file and a complete one are only
  compared by what both tell.
- **Pauses are found where the scripts of Cura leave a comment**, or by the command itself. The height is the one of the first line that is laid
  down afterwards. In a project, it is worked out from the number of the layer, and left out with a raft or with adaptive layers.
- **What is painted in Cura is read in its pictures.** Cura 5.11 and later paint supports, the seam and the extruder. Each painted object has a
  picture that goes around it, where a few bits of every point are for each use, and a text inside says which. Slicebook counts the points of
  each kind, as Cura does, and tells the same things as for the other slicers: which objects, and another fingerprint once it is painted
  otherwise. A picture that cannot be read makes the whole painting unknown, not absent.
- **Supports painted in Cura count even when supports are turned off.** Cura prints them, unlike the other slicers. This was tried with Cura 5.14.1:
  the same object, supports off, has 53 pieces of supports once it is painted, and none without.
- **The name of a profile or of a printer that someone chose is told before sharing.** The script "Display Info on LCD", which comes with Cura,
  writes both of them in the G-code: they are removed from the copy that a visitor gets.

## Consequences

- For two real projects, made by Cura 5.14.1 for one and for two extruders, the 748 values that can be compared with those that Cura writes in a `.ufp`
  are the same. This comparison is one of the tests.
- A project takes 0.2 seconds more to read.
- A later Cura may use something new in a formula. Its value is then unknown, and so are those that depend on it.
- The copy that a visitor gets keeps the text that says how to read a painted picture, written again from what is understood of it. All the other
  texts of a picture go. Without it, the painted supports were lost, and nobody was told.
- The angle of the supports is the one of the slicer. Cura counts it from the vertical, and the others from the bed.
- The files of Cura that were there are read again after the update.

## Alternatives

- **Giving the formulas to Python**: simpler, and it would let any project run what it wants on the server.
- **Shipping the definitions of the printers of Cura**, to complete a G-code: hundreds of files to follow at each version, and a wrong answer for anyone
  who has another one.
- **Showing the values of a standard profile** in place of what a G-code leaves out: a guess that looks like a fact.
