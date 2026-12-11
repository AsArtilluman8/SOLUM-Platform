#!/usr/bin/env bash
set -euo pipefail

# Fact-only startup pack. Runtime output is outside the Git working tree.
# This script does not build, test, load Skills, or choose architecture.

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$SCRIPT_DIR/runtime_paths.sh"
DEFAULT_REPO=$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || true)
REPO_ROOT=${1:-$DEFAULT_REPO}

if [ -z "$REPO_ROOT" ] || ! git -C "$REPO_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'ERROR: repository path required\n' >&2
  exit 2
fi

REPO_ROOT=$(solum_canonical_repo_root "$REPO_ROOT")
UNTRACKED_MODE=${START_PACK_UNTRACKED_MODE:-normal}
MAX_DIRTY_INLINE=${START_PACK_MAX_DIRTY_INLINE:-40}
MAX_MISSION_LINES=${START_PACK_MAX_MISSION_LINES:-160}
MAX_HANDOFF_LINES=${START_PACK_MAX_HANDOFF_LINES:-120}
MAX_RELEVANT_DOCS=${START_PACK_MAX_RELEVANT_DOCS:-8}
MAX_RELEVANT_FILES=${START_PACK_MAX_RELEVANT_FILES:-32}

case "$UNTRACKED_MODE" in
  no|normal|all) ;;
  *) printf 'ERROR: START_PACK_UNTRACKED_MODE must be no|normal|all\n' >&2; exit 2 ;;
esac

RUNTIME_DIR=$(solum_runtime_dir "$REPO_ROOT")
MISSION_FILE=${CURRENT_MISSION_FILE:-$RUNTIME_DIR/CURRENT_MISSION.md}
HANDOFF_FILE=${LAST_HANDOFF_FILE:-$RUNTIME_DIR/LAST_HANDOFF.md}
PACK_FILE=${START_PACK_FILE:-$RUNTIME_DIR/START_PACK.md}
DIRTY_FILE=${START_PACK_DIRTY_FILE:-$RUNTIME_DIR/START_PACK_DIRTY_FILES.txt}
mkdir -p "$RUNTIME_DIR"

STATUS_TMP=$(mktemp "$RUNTIME_DIR/.status.XXXXXX")
PACK_TMP=$(mktemp "$RUNTIME_DIR/.pack.XXXXXX")
EXPECTED_TMP=$(mktemp "$RUNTIME_DIR/.expected.XXXXXX")
ACTUAL_TMP=$(mktemp "$RUNTIME_DIR/.actual.XXXXXX")
trap 'rm -f "$STATUS_TMP" "$PACK_TMP" "$EXPECTED_TMP" "$ACTUAL_TMP"' EXIT

git -c core.quotepath=false -C "$REPO_ROOT" status \
  --porcelain=v1 --branch --untracked-files="$UNTRACKED_MODE" > "$STATUS_TMP"
sed -n '/^## /!p' "$STATUS_TMP" > "$DIRTY_FILE"

awk '
  /^## / { next }
  {
    code=substr($0,1,2)
    path=substr($0,4)
    marker=" -> "
    pos=index(path,marker)
    if (pos > 0) path=substr(path,pos+length(marker))
    kind=(code == "??" ? "UNTRACKED" : "TRACKED")
    print kind "\t" path
  }
' "$STATUS_TMP" > "$ACTUAL_TMP"

extract_section_bullets() {
  local file=$1
  local heading=$2
  [ -f "$file" ] || return 0
  awk -v target="## $heading" '
    $0 == target { inside=1; next }
    inside && /^## / { exit }
    inside && /^- / { sub(/^- /, ""); print }
  ' "$file"
}

extract_section_bullets "$MISSION_FILE" "EXPECTED_DIRTY" |
  sed -E 's/[[:space:]]+[—][[:space:]].*$//' |
  sed -E 's/[[:space:]]+::[[:space:]].*$//' |
  tr -d '`' |
  awk '
    /^NONE$/ || /^$/ { next }
    {
      kind=toupper($1)
      if (kind == "TRACKED" || kind == "UNTRACKED" || kind == "ANY") {
        path=$0
        sub(/^[^[:space:]]+[[:space:]]+/, "", path)
      } else {
        kind="ANY"
        path=$0
      }
      if (path != "") print kind "\t" path
    }
  ' > "$EXPECTED_TMP"

read -r UNDECLARED_COUNT MISSING_EXPECTED_COUNT < <(
  awk -F '\t' '
    FILENAME == ARGV[1] { expectedKind[++count]=$1; expectedPath[count]=$2; next }
    {
      actualKind=$1; actualPath=$2; found=0
      for (i=1; i<=count; i++) {
        kindOk=(expectedKind[i] == "ANY" || expectedKind[i] == actualKind)
        prefix=(substr(expectedPath[i], length(expectedPath[i]), 1) == "/")
        pathOk=(prefix ? index(actualPath, expectedPath[i]) == 1 : actualPath == expectedPath[i])
        if (kindOk && pathOk) { found=1; seen[i]=1 }
      }
      if (!found) unexpected++
    }
    END {
      for (i=1; i<=count; i++) if (!seen[i]) missing++
      printf "%d %d\n", unexpected+0, missing+0
    }
  ' "$EXPECTED_TMP" "$ACTUAL_TMP"
)

BRANCH=$(git -C "$REPO_ROOT" branch --show-current)
HEAD=$(git -C "$REPO_ROOT" rev-parse HEAD)
DIRTY_COUNT=$(wc -l < "$DIRTY_FILE" | tr -d ' ')

print_declared_list() {
  local heading=$1
  local limit=$2
  local found=0
  while IFS= read -r item; do
    item=$(printf '%s' "$item" | tr -d '`')
    [ -n "$item" ] || continue
    if [ "$found" -ge "$limit" ]; then
      printf -- '- `BOUNDED_AT_%s_PATHS`\n' "$limit"
      break
    fi
    printf -- '- `%s`\n' "$item"
    found=$((found + 1))
  done < <(extract_section_bullets "$MISSION_FILE" "$heading")
  [ "$found" -gt 0 ] || printf -- '- `NONE_DECLARED`\n'
}

{
  printf '# SOLUM AGENT START PACK\n\n'
  printf 'Generated (UTC): `%s`\n\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf 'Runtime location: `%s` (outside Git worktree)\n\n' "$RUNTIME_DIR"
  printf '## Git truth\n\n'
  printf -- '- Repo: `%s`\n' "$REPO_ROOT"
  printf -- '- Branch: `%s`\n' "$BRANCH"
  printf -- '- HEAD: `%s`\n' "$HEAD"
  printf -- '- Dirty entries: `%s`\n' "$DIRTY_COUNT"
  printf -- '- Untracked scan: `%s`\n' "$UNTRACKED_MODE"
  printf -- '- Dirty sidecar: `%s`\n' "$DIRTY_FILE"
  printf -- '- Expected dirty rules: `%s`\n' "$(wc -l < "$EXPECTED_TMP" | tr -d ' ')"
  printf -- '- Unexpected dirty: `%s`\n' "$UNDECLARED_COUNT"
  printf -- '- Expected but absent: `%s`\n\n' "$MISSING_EXPECTED_COUNT"
  printf '### Last 5 commits\n\n```text\n'
  git -C "$REPO_ROOT" log -5 --date=short --pretty=format:'%h %ad %s'
  printf '\n```\n\n'
  printf '### Dirty names (first %s)\n\n```text\n' "$MAX_DIRTY_INLINE"
  sed -n "1,${MAX_DIRTY_INLINE}p" "$DIRTY_FILE"
  if [ "$DIRTY_COUNT" -gt "$MAX_DIRTY_INLINE" ]; then
    printf '\n... BOUNDED; open sidecar only for dirty mismatch ...\n'
  fi
  printf '```\n\n'

  UE_ASSET_SKILL='.codex/skills/solum-ue-asset-batch/SKILL.md'
  if [ -f "$REPO_ROOT/$UE_ASSET_SKILL" ]; then
    printf '## UE ASSET WORKFLOW — durable reference\n\n'
    printf -- '- For UE asset/system transfer or behavior parity, read `%s`.\n' "$UE_ASSET_SKILL"
    printf 'Source/version -> dependencies -> shared gaps -> coherent fixes -> batch gate -> execution proof.\n'
    printf 'Not auto-loaded for unrelated missions; current ledger holds progress, not this rule.\n\n'
  fi

  printf '## CURRENT_MISSION\n\n'
  if [ -f "$MISSION_FILE" ]; then
    sed -n "1,${MAX_MISSION_LINES}p" "$MISSION_FILE"
  else
    printf 'MISSING: `%s`\n' "$MISSION_FILE"
  fi
  printf '\n\n## LAST_HANDOFF\n\n'
  if [ -f "$HANDOFF_FILE" ]; then
    sed -n "1,${MAX_HANDOFF_LINES}p" "$HANDOFF_FILE"
  else
    printf 'MISSING: `%s`\n' "$HANDOFF_FILE"
  fi

  printf '\n\n## RELEVANT_DOCS — paths only\n\n'
  print_declared_list "RELEVANT_DOCS" "$MAX_RELEVANT_DOCS"
  printf '\n## RELEVANT_FILES — paths only\n\n'
  print_declared_list "RELEVANT_FILES" "$MAX_RELEVANT_FILES"
  printf '\nOpen exact files/ranges only when the mission needs them. Their contents are not embedded here.\n'
} > "$PACK_TMP"

mv "$PACK_TMP" "$PACK_FILE"
printf 'START_PACK=%s\n' "$PACK_FILE"
printf 'DIRTY_SIDECAR=%s\n' "$DIRTY_FILE"
printf 'RUNTIME_DIR=%s\n' "$RUNTIME_DIR"
printf 'BRANCH=%s\nHEAD=%s\nDIRTY=%s\n' "$BRANCH" "$HEAD" "$DIRTY_COUNT"
printf 'UNDECLARED_DIRTY=%s\nMISSING_EXPECTED=%s\n' "$UNDECLARED_COUNT" "$MISSING_EXPECTED_COUNT"
