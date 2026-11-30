---
name: plan
description: Write an implementation plan to plans/YYYY-MM-DD-<short-name>.md using the Print.Drip template, detailed enough that a Sonnet builder can execute it without re-deciding anything. Use for any non-trivial build after the clarifying questions are answered, before building.
---

# /plan — plan template (Opus thinks, Sonnet types)

Before writing: the clarifying questions are answered (CLAUDE.md §2, one AskUserQuestion round, max 4 questions).
Read only the files the plan touches.

File: `plans/<YYYY-MM-DD>-<short-name>.md`. For a product or tool, use its own `plans/` folder.

```markdown
# Plan: <title>

## Goal
<1–3 lines>

## Acceptance criteria
<numbered, testable. The reviewer checks exactly these.>
1. ...

## Files
| File | Create/Modify | Purpose |

## Steps
<Small, self-contained, in order. Each has: what, where, how to verify.>
1. ... — verify: `<command or check>`

## Data shapes / signatures / PARAMS
<exact names, types, defaults, units (mm, g, ₹)>

## Decisions (and why)
- ...

## Verify (end to end)
<commands, expected numbers. Slicer steps in cloud = "pending PC check".>

## Risks / open questions
```

Rules:
- **Measure before setting a numeric target.** Run the baseline (input file, the owner's hand fix or ground truth, the current tool) and write those numbers in the plan.
  - A target must be reachable by the ground truth itself. Paint Fixer asked for 75% recall and a 97% stripe while the owner's own fix scored about 70% and 94%; that cost 2 build rounds.
  - Write each criterion as `metric ≥ X (baseline Y, owner fix Z)`.
- **Competing criteria:** if two criteria pull against each other (protect details vs remove bleed), say which wins, or give an owner-approved trade-off range.
- **Stop rule:** add "if no setting meets all criteria after round 3, stop and report the trade-off table to the owner".
- **No vague steps.** "Make it nicer" is not a step; "fillet r=1.5 on top edge" is.
- **Printed parts:** state the print orientation, max overhang (45°), min wall/feature (≥1.2 mm), clearances (0.2–0.3 mm per side) and colours (≤4 filaments).
- **Prices** are hypotheses; reference `/price`.
- **Owner approval:** show the plan path and wait for approval, then run `/build-loop`.
- **Log it:** add a `/log` entry "Plan approved: <name>".
