---
name: printability
description: Check an STL/3MF/Blender mesh for FDM printability on the Bambu A1 / Snapmaker U1: watertight (non-manifold edges), loose shells and specks, overhangs beyond 45°, thin walls and wires, bed fit, clearances and solid volume/weight. Also covers fixing Tripo meshes (pillars, extra legs, specks). Use after any model build or edit, or when the owner flags a defect on a screenshot.
---

# /printability — checks before anything goes to a slicer

For large meshes, spawn **print-checker** (Sonnet) and get back only the numbers.

## Checks (report every number)
| Check | How | Pass |
|---|---|---|
| Watertight | bmesh non-manifold edge count | 0. If the input already had some, report before → after and don't add any |
| Shells | connected components | 1 per part. Drop floating fragments under ~50 mm² and report what was dropped |
| Overhang | area of faces with a downward normal steeper than 45° from vertical, in print orientation | Near 0 mm² or flagged with location. Paint supports only where unavoidable, for example hook rods |
| Thin walls / wires | ray or SDF thickness probe | ≥1.2 mm features, ≥0.8 mm walls. Under 2.8 mm on Tripo output usually means a wire artefact |
| Bed fit | bounding box vs bed: A1 256×256, U1 270×270 (CONFIRM), the CLI default about 200 | Over 4 mm margin; a brim needs more |
| Clearances | slide-on / pocket fits | 0.2–0.3 mm per side, marked untested until printed |
| Volume | mesh volume → solid g = cm³ × 1.24 (PLA) | Report it, but say that slicer grams are far lower (infill) |

## Fixing Tripo / AI meshes (lessons from the elephant bracket)
- Never touch the owner's file. A script reads it and writes `<name> vN`.
- Cut unwanted geometry with a prism or boolean that follows the natural surface, so the curve continues (ray-measure either side and interpolate). Don't leave flat pads or fins: stop 0.4–0.7 mm above the surface and blend at 45°.
- Remove loose shells and keep only the main body.
- Verify with probes:
  - 0 vertices in the cut zone
  - the occupancy map is open
  - heights match the pre-cut natural values within 0.05 mm
- Render before and after to `exports/*_before_after.png` for the owner.

## Slicing
- **Cloud:** "pending PC check".
- **PC:** Bambu Studio CLI for the A1 (Bambu PLA Basic), Snapmaker Orca for the U1. Report time and g per plate plus the warnings.
- **Infill:** lightning infill with 3 walls at 0.20 mm cut the elephant from 353 g to 220 g; thicker layers saved time but no filament.
