#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$SCRIPT_DIR/runtime_paths.sh"
TMP_BASE=${TMPDIR:-/tmp}
TEST_ROOT=$(mktemp -d "$TMP_BASE/solum_harness_v2_r3_selftest.XXXXXX")
export SOLUM_AGENT_RUNTIME_DIR="$TEST_ROOT/runtime"
PASS_COUNT=0
TOTAL=11

cleanup() {
  if [ "${SOLUM_SELF_TEST_KEEP:-0}" != 1 ]; then
    case "$TEST_ROOT" in
      "$TMP_BASE"/solum_harness_v2_r3_selftest.*)
        find "$TEST_ROOT" -depth -mindepth 1 -delete
        rmdir "$TEST_ROOT"
        ;;
    esac
  else
    printf 'SELF_TEST_ROOT=%s\n' "$TEST_ROOT"
  fi
}
trap cleanup EXIT

pass() { PASS_COUNT=$((PASS_COUNT + 1)); printf '%s PASS %s\n' "$1" "$2"; }
fail() { printf '%s FAIL %s\n' "$1" "$2"; }

repo_runtime_dir() {
  local root
  root=$(solum_canonical_repo_root "$1")
  solum_runtime_dir "$root"
}

write_runtime_state() {
  local repo=$1
  local dirty_rule=${2:-NONE}
  local relevant_doc=${3:-NONE}
  local runtime_dir
  runtime_dir=$(repo_runtime_dir "$repo")
  mkdir -p "$runtime_dir"
  cat > "$runtime_dir/CURRENT_MISSION.md" <<EOF
# CURRENT MISSION

## MISSION
Synthetic Harness R3 validation.

## MODE
ENGINEERING

## GOAL
Validate external runtime state and FAST_START mechanics.

## SUCCESS_CRITERIA
- Gate returns the expected typed result without dirtying Git.

## SOURCE_BASELINE
- Build/commit: synthetic baseline
- Evidence: local Git truth

## CURRENT_STATE
- Proven: synthetic repository exists
- Unknown: NONE

## ALLOWED_CHANGES
- external synthetic runtime state only

## DO_NOT_TOUCH
- external repositories

## RELEVANT_DOCS
- $relevant_doc

## RELEVANT_FILES
- base.txt

## CURRENT_BRANCH
- Expected branch: \`main\`
- Expected HEAD/checkpoint: \`WORKTREE_ONLY\`

## EXPECTED_DIRTY
- $dirty_rule

## CHECKPOINT
- Last verified state: committed synthetic code checkpoint
- Evidence: Git status

## NEXT_ACTION
Run FAST_START once.
EOF
  cat > "$runtime_dir/LAST_HANDOFF.md" <<'EOF'
# LAST HANDOFF

## WHAT WAS DONE
- Synthetic baseline created.

## WHAT WAS PROVEN
- Git repository has a code checkpoint.

## NEXT EXACT ACTION
1. Run FAST_START.
EOF
}

create_repo() {
  local name=$1
  local dirty_rule=${2:-NONE}
  local relevant_doc=${3:-NONE}
  local create_state=${4:-YES}
  local repo="$TEST_ROOT/$name"
  mkdir -p "$repo"
  git -C "$repo" init -q -b main
  git -C "$repo" config user.name 'Harness Self Test'
  git -C "$repo" config user.email 'harness-self-test@invalid.local'
  printf 'baseline\n' > "$repo/base.txt"
  if [ "$relevant_doc" != NONE ]; then
    mkdir -p "$repo/$(dirname "$relevant_doc")"
    printf 'SENTINEL_DO_NOT_AUTOLOAD\n' > "$repo/$relevant_doc"
  fi
  git -C "$repo" add .
  git -C "$repo" commit -q -m baseline
  if [ "$create_state" = YES ]; then
    write_runtime_state "$repo" "$dirty_rule" "$relevant_doc"
  fi
  printf '%s\n' "$repo"
}

run_gate() {
  bash "$SCRIPT_DIR/fast_start_gate.sh" "$1" 2>&1
}

status_hash() {
  git -C "$1" status --porcelain=v1 --untracked-files=all | sha256sum | awk '{print $1}'
}

# A: clean valid repo -> OK and status unchanged.
repo_a=$(create_repo test_a)
before_a=$(status_hash "$repo_a")
set +e; out_a=$(run_gate "$repo_a"); code_a=$?; set -e
after_a=$(status_hash "$repo_a")
pack_a=$(printf '%s\n' "$out_a" | sed -n 's/.* pack=//p')
pack_a_lines=$([ -f "$pack_a" ] && wc -l < "$pack_a" || printf UNKNOWN)
if [ "$code_a" -eq 0 ] && printf '%s' "$out_a" | grep -q FAST_START_OK && \
   [ "$before_a" = "$after_a" ] && [ ! -e "$repo_a/.agent" ]; then
  pass TEST_A "clean_before=$before_a clean_after=$after_a start_pack_lines=$pack_a_lines"
else
  fail TEST_A "code=$code_a before=$before_a after=$after_a output=$out_a"
fi

# B: missing mission -> MISSING_CONTEXT.
repo_b=$(create_repo test_b)
runtime_b=$(repo_runtime_dir "$repo_b")
mv "$runtime_b/CURRENT_MISSION.md" "$TEST_ROOT/test_b_missing_mission.md"
set +e; out_b=$(run_gate "$repo_b"); code_b=$?; set -e
if [ "$code_b" -ne 0 ] && printf '%s' "$out_b" | grep -q 'FAST_START_MISSING_CONTEXT.*MISSION_MISSING'; then
  pass TEST_B "missing mission rejected"
else
  fail TEST_B "code=$code_b output=$out_b"
fi

# C: placeholder mission -> MISSING_CONTEXT.
repo_c=$(create_repo test_c)
runtime_c=$(repo_runtime_dir "$repo_c")
sed -i 's/Expected branch: `main`/Expected branch: `<branch>`/' "$runtime_c/CURRENT_MISSION.md"
set +e; out_c=$(run_gate "$repo_c"); code_c=$?; set -e
if [ "$code_c" -ne 0 ] && printf '%s' "$out_c" | grep -q 'FAST_START_MISSING_CONTEXT.*UNFILLED_PLACEHOLDER'; then
  pass TEST_C "placeholder rejected"
else
  fail TEST_C "code=$code_c output=$out_c"
fi

# D: HEAD mismatch -> CHECKPOINT_MISMATCH.
repo_d=$(create_repo test_d)
runtime_d=$(repo_runtime_dir "$repo_d")
sed -i 's/WORKTREE_ONLY/0000000/' "$runtime_d/CURRENT_MISSION.md"
set +e; out_d=$(run_gate "$repo_d"); code_d=$?; set -e
if [ "$code_d" -ne 0 ] && printf '%s' "$out_d" | grep -q 'FAST_START_CHECKPOINT_MISMATCH.*HEAD_MISMATCH'; then
  pass TEST_D "HEAD mismatch rejected"
else
  fail TEST_D "code=$code_d output=$out_d"
fi

# E: unexpected dirty -> DIRTY_MISMATCH.
repo_e=$(create_repo test_e)
printf 'unexpected\n' > "$repo_e/unexpected.txt"
set +e; out_e=$(run_gate "$repo_e"); code_e=$?; set -e
if [ "$code_e" -ne 0 ] && printf '%s' "$out_e" | grep -q FAST_START_WARN_DIRTY_MISMATCH; then
  pass TEST_E "unexpected dirty rejected"
else
  fail TEST_E "code=$code_e output=$out_e"
fi

# F: expected untracked directory prefix -> OK.
repo_f=$(create_repo test_f 'UNTRACKED expected-dir/')
mkdir -p "$repo_f/expected-dir/nested"
printf 'expected\n' > "$repo_f/expected-dir/nested/value.txt"
set +e; out_f=$(run_gate "$repo_f"); code_f=$?; set -e
if [ "$code_f" -eq 0 ] && printf '%s' "$out_f" | grep -q FAST_START_OK; then
  pass TEST_F "expected untracked prefix accepted"
else
  fail TEST_F "code=$code_f output=$out_f"
fi

# G: relevant path listed; content not embedded.
repo_g=$(create_repo test_g NONE docs/relevant.md)
pack_output=$(bash "$SCRIPT_DIR/make_agent_start_pack.sh" "$repo_g")
pack_g=$(printf '%s\n' "$pack_output" | sed -n 's/^START_PACK=//p')
if grep -q 'docs/relevant.md' "$pack_g" && ! grep -q SENTINEL_DO_NOT_AUTOLOAD "$pack_g"; then
  pass TEST_G "relevant path listed without content"
else
  fail TEST_G "pack=$pack_g"
fi

# H: update active mission + handoff externally; gate keeps repo clean.
repo_h=$(create_repo test_h)
runtime_h=$(repo_runtime_dir "$repo_h")
before_h=$(status_hash "$repo_h")
printf '\nRuntime mission update H.\n' >> "$runtime_h/CURRENT_MISSION.md"
printf '\nRuntime handoff update H.\n' >> "$runtime_h/LAST_HANDOFF.md"
set +e; out_h=$(run_gate "$repo_h"); code_h=$?; set -e
after_h=$(status_hash "$repo_h")
if [ "$code_h" -eq 0 ] && [ "$before_h" = "$after_h" ] && [ ! -e "$repo_h/.agent" ]; then
  pass TEST_H "mission_and_handoff_external clean_before=$before_h clean_after=$after_h"
else
  fail TEST_H "code=$code_h before=$before_h after=$after_h output=$out_h"
fi

# I: several handoff updates keep repo clean.
repo_i=$(create_repo test_i)
runtime_i=$(repo_runtime_dir "$repo_i")
before_i=$(status_hash "$repo_i")
for revision in 1 2 3; do
  printf '\nRelay revision %s.\n' "$revision" >> "$runtime_i/LAST_HANDOFF.md"
  run_gate "$repo_i" >/dev/null
done
after_i=$(status_hash "$repo_i")
if [ "$before_i" = "$after_i" ] && [ ! -e "$repo_i/.agent" ]; then
  pass TEST_I "three_handoff_updates clean_before=$before_i clean_after=$after_i"
else
  fail TEST_I "before=$before_i after=$after_i"
fi

# J: whole runtime state absent -> MISSING_CONTEXT.
repo_j=$(create_repo test_j NONE NONE NO)
runtime_j=$(repo_runtime_dir "$repo_j")
set +e; out_j=$(run_gate "$repo_j"); code_j=$?; set -e
if [ "$code_j" -ne 0 ] && [ ! -e "$runtime_j" ] && printf '%s' "$out_j" | grep -q FAST_START_MISSING_CONTEXT; then
  pass TEST_J "absent runtime rejected without creating it"
else
  fail TEST_J "code=$code_j runtime_exists=$([ -e "$runtime_j" ] && printf YES || printf NO) output=$out_j"
fi

# K: two repos receive distinct repo-key/runtime directories.
repo_k1=$(create_repo test_k1)
repo_k2=$(create_repo test_k2)
runtime_k1=$(repo_runtime_dir "$repo_k1")
runtime_k2=$(repo_runtime_dir "$repo_k2")
if [ "$runtime_k1" != "$runtime_k2" ] && [ -d "$runtime_k1" ] && [ -d "$runtime_k2" ]; then
  pass TEST_K "runtime_1=$runtime_k1 runtime_2=$runtime_k2"
else
  fail TEST_K "runtime_1=$runtime_k1 runtime_2=$runtime_k2"
fi

printf 'SELF_TESTS=%s/%s\n' "$PASS_COUNT" "$TOTAL"
[ "$PASS_COUNT" -eq "$TOTAL" ]

