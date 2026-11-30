---
name: mesh-surgery
description: Fix a local defect in the owner's existing STL/3MF (extra leg, pillar, web, speck, broken tail, mismatched foot, colour-bleed geometry) without touching the rest of the model. Use when the owner marks a problem on a screenshot or asks to remove/rebuild/reshape one part of a Tripo or sculpted mesh.
---

# /mesh-surgery — change one zone, keep everything else byte-identical

Lessons from the elephant bracket (pillar, speck, tail, leg 2 creases, leg 2 foot) and Remi.

## 1. Lock the input
- **Never write to the owner's file.** Record `sha256` and the face count of the input in the log.
- Write versioned outputs next to it: `<name> - <fix>.stl`, then `... v2`.
- **3MF input:** convert with its build transform and check it matches the old STL (to 1e-5 mm) before cutting.

## 2. Confirm the zone with the owner
- Render the zone highlighted in red, front and side, to `exports/<fix>_highlight.png`.
- Get a "yes, that one" before cutting. Wrong-zone cuts cost a whole round.

## 3. Pick the method (cheapest that works)
| Defect | Method |
|---|---|
| Post, web, pillar, extra leg, speck | Cut a prism over the zone. Its far end follows the natural surface: ray-measure either side and interpolate, or fit a quadratic to clean points. Stop 0.4–0.7 mm above the neighbouring surface and blend at 45°, so there are no fins or flat pads. |
| A part that must match another part (foot, ear, horn) | Measure the good part's relief and build a heightfield target from it. Cut the zone out as a solid, add the new solid, and do the booleans in **manifold3d**. |
| Loose fragments | Keep only the main shell and report each dropped shell's area. |

- **Blender booleans, vertex warps and cut-and-fill patches fail** on Tripo/smoothed meshes with micron-thin overlapping sheets (4 failed attempts on the elephant foot). Use manifold3d for anything near such a zone.
- **Splice:** after the boolean, keep every triangle outside the zone from the input (byte-identical) and replace only the zone.
- **Seams:** where the new surface meets the old almost tangentially, add a 0.05 mm step or offset footprints, or you get slivers.

## 4. Checks (report every number)
- watertight, every edge used exactly twice, 1 shell
- self-intersections: new = 0; list the known old pairs
- input faces outside the zone that changed = 0; bounds identical
- shape error vs target (RMS and max, mm); no sealed internal pockets (negative volume)
- 0 vertices left in the cut zone (probe)

## 5. Show and log
- Before/after renders from the owner's screenshot angle: `exports/<fix>_before_after.png`.
- `/log` in the product log: input sha, method, checks, and anything left.
- Mark the result "pending PC check" (open in the slicer: repair prompt? detail visible in slice preview?).
- **Multi-step or risky fix:** `/plan` → `/build-loop`. Baseline numbers come from the input (see `/plan`).
