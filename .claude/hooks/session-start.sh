#!/bin/bash
# Auto-resume: put a short "where we left off" context into new sessions (cloud + PC).
# Prints the last root log entries and the open items of this repo. Cheap: ~40 lines.
input="$(cat 2>/dev/null || true)"
case "$input" in *'"source":"compact"'*|*'"source": "compact"'*) exit 0;; esac   # context already summarised
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
[ -f session.log ] || exit 0

echo "=== Auto-resume (from .claude/hooks/session-start.sh) ==="
echo "Branch: $(git rev-parse --abbrev-ref HEAD 2>/dev/null)  |  last commits:"
git log --oneline -3 2>/dev/null | sed 's/^/  /'
echo "--- session.log (last 20 lines) ---"
tail -n 20 session.log
echo "--- open items (newest per log) ---"
for f in session.log products/*/session.log tools/*/session.log; do
  [ -f "$f" ] || continue
  line="$(grep -i -E "pending PC check|BLOCKED|undecided|owner decision" "$f" 2>/dev/null | tail -n 1 | cut -c1-200)"
  [ -n "$line" ] && echo "[$(dirname "$f")] $line"
done
echo "=== Give the owner a 2-3 line 'where we left off' + open items before starting. Read a product/tool log only if the task needs it. ==="
exit 0
