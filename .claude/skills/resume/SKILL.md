---
name: resume
description: Start-of-session catch-up for Print.Drip. Reads only the tail of the root session.log (and the active tool/product log), lists open "pending PC check" items and prints a 2–3 line "where we left off". Use at the start of every session or when the user says resume / where were we / continue.
---

# /resume — cheap session start

Goal: get context in about 1–2k tokens, not by reading every log in full.

1. `git status -sb` and `git log --oneline -5`. In a PC session, run `git pull` first.
2. Read the **last 40 lines** of the root `session.log`: `tail -n 40 session.log`.
3. If the user named a product or tool, or the last entry points to one ("see products/X/session.log"), read the last 30 lines of that log only.
4. Open items: `grep -rn -i "pending PC check\|Not verified\|Next:" --include=session.log . | tail -n 15`.
5. Print exactly:
   ```
   Where we left off: <2–3 lines>
   Open: <pending PC checks / next steps, max 5 bullets>
   ```
6. Read `docs/BUSINESS_CONTEXT.md` only by section (`grep -n "^# "` first), and only when the task needs it.

If a log is longer than 300 lines, suggest archiving it with `/log archive`.
To summarise many logs at once, spawn the **log-scout** agent (Haiku) instead of reading them yourself.
