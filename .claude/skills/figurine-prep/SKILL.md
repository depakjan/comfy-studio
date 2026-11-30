---
name: figurine-prep
description: Prepare a multicolour painted figurine 3MF (Tripo/Hi3D/Orca-painted) for printing with the Paint Fixer tool — paint cleanup, size scaling, orientation search, fragile colour starts, N copies and the U1 preset — then hand the owner an Orca checklist. Use for figurines like Remi, Harry, Chun Li, or when paint bleeds, specks, support scars or first-colour-layer failures come up.
---

# /figurine-prep — Paint Fixer pipeline

Tool: `tools/paint-fixer`. Read its `README.md` and the tail of its `session.log` first; the CLI flags may have changed.
- **PC:** the tool folder must be pulled.
- **Cloud:** run it only if the paint-fixer repo is in this session.

## 1. Inputs
- The owner's 3MF is **read-only**. Copy it to `work/` and write outputs to `out/`. The CLI refuses `--out` = an input path.
- Ask:
  - target height (mm)
  - printer (U1 by default for multicolour, since it has no AMS swap time)
  - copies
  - protected details: face, eyes, badges, stripes

## 2. Run
```
paintfix fix work/<name>.3mf --out out/<name>_auto.3mf --profile safe --orient auto --copies <N> --preset u1
```
- `--profile safe` is the owner's default (21 Nov). Use `strong` only when asked.
- If there are more than 4 colours or the texture is off-palette, add `--palette auto`. The U1 default palette gave ΔE 17.7 on a texture with no close colour.
- If the model is scaled down (48 mm Harry/Chun Li tests), check the size-scaled thresholds in the report.

## 3. Read the report (`out/<name>_auto_report/`)
- **Repaint per stage (mm²):** look out for whole details that were repainted (a boot or badge stripe).
- **Protect %** on the face and eyes: under 99% means the eyes are bleeding.
- **Orientation top 3:** visible-scar score (face 12, skin 4, front ×2, clothing 2, hair 0.7) and support volume. Remi's best was head-down, tilted 34° face-up: face scar 0, skin 55 mm². Plain angle tilts (65°) put supports on the whole back.
- **Fragile starts:** every colour must start with ≥2 mm² in its first 0.6 mm. A 0.04 mm³ yellow start caused Remi's failed 2-copy print.

## 4. What it can't fix
- Bleeds 2–4 mm wide, as wide as real details: list them for manual Orca painting.
- Semantic recolours the owner wants (a different colour choice) are owner work.

## 5. Owner's Orca checklist (pending PC check)
- Opens with N instances, correct colours, and supports only where the report says.
- **U1 multicolour settings:**
  - support and interface on filament 2
  - prime volume 35
  - standby −50 °C, not −150
  - gap infill 40 mm/s, filter gaps 0.5
  - top Z distance 0.2
- Consider 0.12 mm variable layer height on the head.
- Then slice and print.

`/log` in `products/<name>/session.log`: the command, report numbers, orientation, and what is left for manual painting.
