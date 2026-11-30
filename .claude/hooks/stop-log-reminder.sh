#!/bin/bash
# Log reminder: if the session changed files but no session.log, ask Claude to /log before stopping (once).
input="$(cat 2>/dev/null || true)"
case "$input" in *'"stop_hook_active":true'*|*'"stop_hook_active": true'*) exit 0;; esac   # never loop
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --git-dir >/dev/null 2>&1 || exit 0

# Files changed vs the remote branch (committed but unpushed) plus uncommitted/untracked.
upstream="$(git rev-parse --abbrev-ref '@{u}' 2>/dev/null)"
changed="$( { git status --porcelain 2>/dev/null | cut -c4-; [ -n "$upstream" ] && git diff --name-only "$upstream"...HEAD 2>/dev/null; } | sort -u )"
[ -z "$changed" ] && exit 0
echo "$changed" | grep -q "session.log" && exit 0
# Ignore pure scratch/export noise.
echo "$changed" | grep -v -E '(^|/)(exports|out|work|renders)/|\.(png|stl|3mf|gcode)$' | grep -q . || exit 0

printf '%s\n' '{"decision":"block","reason":"Files changed this session but no session.log was updated. If this was a major step (decision, build, fix, blocker, owner preference), run /log (product/tool log + one-line root pointer) and commit it with the change. If it was trivial, say so in one line and stop."}'
exit 0
