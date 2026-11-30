---
name: build-loop
description: Execute an approved plan with the owner's build–review loop. Sonnet (plan-builder agent) builds, Opus (opus-reviewer agent) reviews against the plan's acceptance criteria, Opus writes a revised plan on FAIL and Sonnet rebuilds, and Opus builds it itself after 2 failed Sonnet rounds. Use after a plan in plans/ is approved, or when the user says build it / go / execute the plan.
---

# /build-loop — Sonnet builds, Opus reviews

Input: path to an approved plan (`plans/<date>-<name>.md`).

## Loop
```
round = 1, plan = <approved plan>
while round <= 2:
    Agent(subagent_type="plan-builder", prompt="Execute <plan>. Report per the agent format.")
    Agent(subagent_type="opus-reviewer", prompt="Review the build of <plan> against its acceptance criteria. Builder report: <report>")
    if verdict == PASS: break
    plan = reviewer's revised plan path (plans/<name>-r<round+1>.md)
    round += 1
if still FAIL after round 2:
    Agent(subagent_type="plan-builder", model="opus", prompt="Execute <latest plan>. Earlier Sonnet attempts failed on: <reasons>.")
    Agent(subagent_type="opus-reviewer", ...)  # final review
```

## Rules
- **Brief the builder tightly:** plan path, files to touch, and the verify commands. Never "explore the repo".
- **PLAN-WRONG is not a failed round.** If the reviewer finds that a criterion is unreachable (above the owner's own ground truth, or two criteria conflict), don't count it as a failed Sonnet round.
  - Show the owner the proposed criterion change with numbers.
  - Get an OK and log it ("Owner approved r2 criteria"), then rebuild.
  - Never lower a target silently.
- **Trade-off stop:** when the stop rule triggers, give the owner a short table of settings → metrics, with a recommendation. The owner picks (as with Paint Fixer Safe vs Strong). Keep uncommitted tool changes until then.
- **Builder blocked or the plan is wrong:** if the builder reports BLOCKED, don't count it as a round. Fix the plan (Opus) or ask the owner.
- **One build at a time** on the same files. At most 2–3 agents in parallel, and only for independent pieces.
- **Reviewer scope:** the reviewer only checks the acceptance criteria, the non-negotiables (CLAUDE.md) and a regression of existing features. It does not restyle code.
- **Small tasks:** for a one-step or a few-line change, skip the loop and do it inline.
- **Finish:**
  1. Show the owner the result (screenshots, numbers, files).
  2. `/log` the outcome: rounds used, what failed and why. This shows over time what Sonnet does badly.
  3. Commit.
  4. Mark any slicer or print step "pending PC check".
