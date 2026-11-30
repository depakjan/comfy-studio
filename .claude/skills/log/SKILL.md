---
name: log
description: Append a correctly formatted entry to session.log (root and/or a tool/product log) after a major step: a decision, an approved plan, a built feature, a bug found or fixed, a blocker or an owner preference. Also handles "/log next" (an end-of-session Next steps entry) and "/log archive" (log rotation). Use whenever CLAUDE.md asks for a log entry.
---

# /log — session.log entries

## Where
- **The work is on one product or tool:** put the full entry in `products/<name>/session.log` or `tools/<tool>/session.log`. Add a **one-line pointer** to the root `session.log`: `- <what>; see products/<name>/session.log`.
- **Business-wide decisions** (pricing, channels, priorities, workflow) go in the root `session.log` only.
- Commit the log in the **same commit** as the change, because the logs are the shared memory between the PC and the phone.

## Format (append to the bottom, never edit old entries)
```
## YYYY-MM-DD HH:MM — <short title>
- What: ...
- Why / decision: ...
- Files: ...
- Next: ...
```
- Get the time with `date "+%Y-%m-%d %H:%M"`. Append with `cat >> file <<'EOF'`; don't read and rewrite the whole file.
- 3–6 bullets, facts only. Numbers (grams, time, mm) beat adjectives.
- Write "Not verified" or "pending PC check" for anything not sliced or printed. Never claim it.
- Unvalidated demand or prices are **hypotheses**.

## /log next
End-of-session entry titled `Next steps`. List the ordered next actions and the pending PC checks.

## /log archive (when a log is over 300 lines)
1. Move every entry older than the newest 15 into `logs/archive/<name>-<YYYY>.log`, verbatim. Create the folder if it doesn't exist.
2. Put a `## Current state (as of <date>)` block at the top of the live log: status, versions, open items, key numbers. Then the newest 15 entries.
3. Nothing is deleted, only moved, so history stays intact.
