#!/usr/bin/env bash
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$SCRIPT_DIR/runtime_paths.sh"
DEFAULT_REPO=$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || true)
REPO_ROOT=${1:-$DEFAULT_REPO}

fail_context() {
  printf 'FAST_START_MISSING_CONTEXT owner=fast_start reason=%s action=STOP_SOURCE_EDIT\n' "$1"
  exit 2
}

if [ -z "$REPO_ROOT" ] || ! git -C "$REPO_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'FAST_START_INTERNAL_ERROR owner=fast_start reason=REPO_NOT_FOUND action=STOP_SOURCE_EDIT\n'
  exit 4
fi

REPO_ROOT=$(solum_canonical_repo_root "$REPO_ROOT")
RUNTIME_DIR=$(solum_runtime_dir "$REPO_ROOT")
MISSION_FILE=${CURRENT_MISSION_FILE:-$RUNTIME_DIR/CURRENT_MISSION.md}
HANDOFF_FILE=${LAST_HANDOFF_FILE:-$RUNTIME_DIR/LAST_HANDOFF.md}

if PREFLIGHT_OUTPUT=$(python3 "$SCRIPT_DIR/agent_preflight.py" "$REPO_ROOT"); then
  printf '%s\n' "$PREFLIGHT_OUTPUT"
else
  printf '%s\n' "$PREFLIGHT_OUTPUT"
  exit 4
fi
if ! printf '%s' "$PREFLIGHT_OUTPUT" | python3 -c 'import json,sys; h=json.load(sys.stdin)["source_hashes"]; sys.exit(bool(h["omitted"] or any(f["status"] != "MATCH" for f in h["files"])))'; then
  printf 'FAST_START_CHECKPOINT_MISMATCH owner=fast_start reason=MISSION_SOURCE_HASH_MISMATCH_OR_UNAVAILABLE action=STOP_SOURCE_EDIT\n'
  exit 3
fi

[ -f "$MISSION_FILE" ] || fail_context MISSION_MISSING
[ -f "$HANDOFF_FILE" ] || fail_context HANDOFF_MISSING

MISSION_CHECK=$(mktemp "${TMPDIR:-/tmp}/solum_mission_check.XXXXXX")
trap 'rm -f "$MISSION_CHECK"' EXIT
sed -E 's/<!--.*-->//g' "$MISSION_FILE" > "$MISSION_CHECK"

if grep -Eq '<[^>]+>|\b(TBD|TODO|FILL_ME)\b' "$MISSION_CHECK"; then
  fail_context UNFILLED_PLACEHOLDER
fi

section_has_value() {
  local heading=$1
  awk -v target="## $heading" '
    $0 == target { inside=1; next }
    inside && /^## / { exit }
    inside {
      line=$0
      gsub(/^[[:space:]]+|[[:space:]]+$/, "", line)
      if (line != "" && line !~ /^<!--/ && line !~ /^-->/) found=1
    }
    END { exit(found ? 0 : 1) }
  ' "$MISSION_CHECK"
}

for heading in \
  MISSION MODE GOAL SUCCESS_CRITERIA SOURCE_BASELINE CURRENT_STATE \
  ALLOWED_CHANGES DO_NOT_TOUCH RELEVANT_DOCS RELEVANT_FILES \
  CURRENT_BRANCH EXPECTED_DIRTY CHECKPOINT NEXT_ACTION; do
  section_has_value "$heading" || fail_context "MISSING_REQUIRED_FIELD_${heading}"
done

section_first_value() {
  local heading=$1
  awk -v target="## $heading" '
    $0 == target { inside=1; next }
    inside && /^## / { exit }
    inside {
      line=$0
      gsub(/[`[:space:]]/, "", line)
      if (line != "") { print line; exit }
    }
  ' "$MISSION_CHECK"
}

mode=$(section_first_value MODE)
case "$mode" in
  PROBE|ENGINEERING|HARDENING) ;;
  *) fail_context INVALID_MODE ;;
esac

if [ "$mode" = PROBE ]; then
  section_has_value PROBE_VALUE_GATE || fail_context MISSING_PROBE_VALUE_GATE
  section_has_value QUALITY_GATE || fail_context MISSING_QUALITY_GATE
  grep -q 'Minimum worthwhile result:' "$MISSION_CHECK" || fail_context MISSING_PROBE_THRESHOLD
  grep -Eq 'A_IDENTICAL|B_PERCEPTUALLY_EQUIVALENT' "$MISSION_CHECK" || fail_context MISSING_QUALITY_AB_GATE
  grep -q 'C_NOTICEABLE_DEGRADATION' "$MISSION_CHECK" || fail_context MISSING_QUALITY_C_REJECT
fi

expected_branch=$(sed -n 's/^- Expected branch: `\([^`]*\)`.*/\1/p' "$MISSION_CHECK" | head -n 1)
expected_head=$(sed -n 's/^- Expected HEAD\/checkpoint: `\([^`]*\)`.*/\1/p' "$MISSION_CHECK" | head -n 1)
[ -n "$expected_branch" ] || fail_context EXPECTED_BRANCH_MISSING
[ -n "$expected_head" ] || fail_context EXPECTED_HEAD_MISSING

actual_branch=$(git -C "$REPO_ROOT" branch --show-current)
actual_head=$(git -C "$REPO_ROOT" rev-parse HEAD)

if [ "$expected_branch" != "$actual_branch" ]; then
  printf 'FAST_START_CHECKPOINT_MISMATCH owner=fast_start reason=BRANCH_MISMATCH expected=%s actual=%s action=STOP_SOURCE_EDIT\n' \
    "$expected_branch" "$actual_branch"
  exit 3
fi

if [ "$expected_head" != WORKTREE_ONLY ]; then
  if ! printf '%s' "$expected_head" | grep -Eq '^[0-9a-fA-F]{7,40}$'; then
    fail_context EXPECTED_HEAD_INVALID
  fi
  case "$actual_head" in
    "$expected_head"*) ;;
    *)
      printf 'FAST_START_CHECKPOINT_MISMATCH owner=fast_start reason=HEAD_MISMATCH expected=%s actual=%s action=STOP_SOURCE_EDIT\n' \
        "$expected_head" "$actual_head"
      exit 3
      ;;
  esac
fi

PACK_OUTPUT=$(
  CURRENT_MISSION_FILE="$MISSION_FILE" LAST_HANDOFF_FILE="$HANDOFF_FILE" \
    bash "$SCRIPT_DIR/make_agent_start_pack.sh" "$REPO_ROOT"
)
undeclared=$(printf '%s\n' "$PACK_OUTPUT" | sed -n 's/^UNDECLARED_DIRTY=//p')
missing_expected=$(printf '%s\n' "$PACK_OUTPUT" | sed -n 's/^MISSING_EXPECTED=//p')
pack_path=$(printf '%s\n' "$PACK_OUTPUT" | sed -n 's/^START_PACK=//p')
dirty_count=$(printf '%s\n' "$PACK_OUTPUT" | sed -n 's/^DIRTY=//p')

if [ "${undeclared:-0}" -gt 0 ] || [ "${missing_expected:-0}" -gt 0 ]; then
  printf 'FAST_START_WARN_DIRTY_MISMATCH owner=fast_start reason=EXPECTED_ACTUAL_DIRTY_MISMATCH undeclared=%s missing_expected=%s action=STOP_SOURCE_EDIT pack=%s\n' \
    "${undeclared:-UNKNOWN}" "${missing_expected:-UNKNOWN}" "$pack_path"
  exit 3
fi

if [ "${dirty_count:-0}" -gt 0 ]; then
  printf 'FAST_START_KNOWN_DIRTY owner=fast_start reason=DECLARED_DIRTY_BASELINE entries=%s action=REVIEW_TASK_SCOPE_NO_AUTOMATIC_BAN\n' "$dirty_count"
fi

printf 'FAST_START_OK owner=fast_start branch=%s head=%s action=READ_START_PACK pack=%s\n' \
  "$actual_branch" "$actual_head" "$pack_path"
