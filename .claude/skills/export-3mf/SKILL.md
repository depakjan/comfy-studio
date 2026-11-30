---
name: export-3mf
description: Write a multicolour 3MF that opens correctly (colours assigned, one object, 4 filament slots) in Bambu Studio (A1), OrcaSlicer and Snapmaker Orca (U1). Encodes the lessons from Ornament Studio and Wind Vortex. Use whenever a product script exports a 3MF or a slicer imports it without colours or as many objects.
---

# /export-3mf — the universal slicer 3MF

**Don't reinvent it.** Copy `write_3mf` from `products/wind-vortex-light-base/build_wind_vortex.py` (around line 590) and `project_settings_template.json`. The same format comes from christmas-ornament-studio's `universal_project_settings.json`.

## Required (each one was a real bug)
1. **Application tag:** the 3D model metadata must have `<metadata name="Application">BambuStudio-01.07.04.52</metadata>`, or Bambu ignores the project settings.
2. **One object:** an assembly object with each part as a component. Plain separate objects import as "multiple objects".
3. **Per-part filament:** `Metadata/model_settings.config` gives every part an `extruder` (1-based). `basematerials` colours are ignored by slicers.
4. **4 filament slots:** `Metadata/project_settings.config` is built from the template, with **filament_* keys only** (no gcode or bed keys). Set `filament_colour[i]` and `filament_multi_colour[i]`.
   - A1: Bambu PLA Basic.
   - U1: Snapmaker PLA Basic (Orca has no Bambu PLA profile for the U1).
5. **Layout:** parts sit diagonally, centred on `plate_size` (default 256; use 200 for CLI tests).
6. **Compression:** a plain, compressed `.3mf` zip.

## Verify
- Unzip and check: Application tag, one `<object>` with components, an extruder per part, 4 `filament_colour` entries.
- **PC:** run the ornament repo `test/slice.ps1`.
  - The gcode header `; filament: N` is the truth. Bambu's result.json ids are misleading.
  - The Snapmaker Orca CLI crashes (0xC0000005) on this PC even on a plain STL; use the GUI.
- **Cloud:** "pending PC check: open in Bambu Studio and Snapmaker Orca GUI, confirm colours".

## Routing tip
Multicolour batches are 2–2.6× faster on the U1 (no AMS change time). Send 1–2 colour designs to the A1.
