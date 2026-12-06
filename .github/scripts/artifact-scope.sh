#!/usr/bin/env bash
# Determine whether this event can change any published artifact.
set -uo pipefail
affected=true
base=""
default_branch="$DEFAULT_BRANCH"
# THE BASE IS THE MERGE-BASE ON A TOPIC BRANCH, NOT THE PREVIOUS TIP
# (2026-09-02, `lyric-harness/MISSING.md` M-199). Asking
# "did THIS PUSH touch the closure?" makes the question stop being
# asked while its answer is still NO: run #1218 caught `llms.txt`
# stale on the push that staled it, that red was one of ten and went
# unfixed, and every later push touched nothing in the closure -- so
# the branch went green carrying a KNOWN failure and it resurfaced
# only at the merge. "Has anything ON THIS BRANCH touched the
# closure?" keeps asking until it is fixed. Costed before it was
# taken: `freshness` is 13.1 min against a 15.4-min critical path
# (`verify`) on run #1240, so this buys wall-clock nothing and spends
# runner-minutes only. A push to the default branch keeps the
# previous tip, which is that branch's own merge-base.
case "$GITHUB_EVENT_NAME" in
  pull_request) base="$PR_BASE" ;;
  push)
    if [ "$GITHUB_REF_NAME" = "$default_branch" ]; then
      base="$PUSH_BEFORE"
    else
      git fetch --no-tags origin "$default_branch" >/dev/null 2>&1 || true
      base="$(git merge-base FETCH_HEAD "$GITHUB_SHA" 2>/dev/null || echo "")"
      [ -n "$base" ] && echo "Topic branch — base is the merge-base with $default_branch: $base"
    fi
    ;;
esac

if [ -z "$base" ] || [ "$base" = "0000000000000000000000000000000000000000" ]; then
  echo "No usable base commit — assuming artifacts affected."
elif ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  echo "Base commit $base is not present (force-push?) — assuming artifacts affected."
# --no-renames: a rename lists its OLD path too, so moving a build
# input out of the closure still counts as touching it.
elif ! changed=$(git diff --no-renames --name-only "$base" "$GITHUB_SHA" 2>/dev/null); then
  echo "Could not compute a diff — assuming artifacts affected."
elif [ -z "$changed" ]; then
  echo "Empty diff — assuming artifacts affected."
else
  echo "Changed files:"
  echo "$changed" | sed 's/^/  /'
  # Classify every changed path against the derived closure. Prints
  # true/false; CODEX_CLOSURE_VERBOSE puts the per-path reason in the
  # log so a "rebuilding" decision is always attributable to a file.
  # Uses only node builtins + git, so it runs before setup-node/npm ci.
  # Paths go on stdin (a long diff outgrows ARG_MAX), and only a
  # literal "false" skips: a classifier that failed answers neither.
  ans="$(printf '%s\n' "$changed" | CODEX_CLOSURE_VERBOSE=1 node scripts/check_build_closure.js --affected -)"
  case "$ans" in
    true) echo "→ at least one changed path is in the artifact build closure; rebuilding." ;;
    false)
      affected=false
      echo "→ no changed path is read by any artifact builder." ;;
    *) echo "→ the closure classifier gave no answer (${ans:-empty}) — assuming artifacts affected." ;;
  esac
fi
echo "artifacts_affected=$affected" >> "$GITHUB_OUTPUT"
echo "artifacts_affected=$affected"
