#!/usr/bin/env bash

# Single owner for per-repository external Harness V2 runtime paths.
# Safe to source; when executed, prints paths and does not create files.

solum_canonical_repo_root() {
  local candidate=$1
  if [ -z "$candidate" ] || ! git -C "$candidate" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    return 1
  fi
  (cd "$candidate" && pwd -P)
}

solum_repo_key() {
  local repo_root=$1
  if command -v sha256sum >/dev/null 2>&1; then
    printf '%s' "$repo_root" | sha256sum | awk '{print substr($1,1,16)}'
  else
    printf '%s' "$repo_root" | cksum | awk '{print $1}'
  fi
}

solum_runtime_base() {
  printf '%s\n' "${SOLUM_AGENT_RUNTIME_DIR:-${XDG_STATE_HOME:-${HOME:-/tmp}/.local/state}/solum-codex}"
}

solum_runtime_dir() {
  local repo_root=$1
  printf '%s/%s\n' "$(solum_runtime_base)" "$(solum_repo_key "$repo_root")"
}

solum_print_runtime_paths() {
  local repo_root=$1
  local runtime_dir
  runtime_dir=$(solum_runtime_dir "$repo_root")
  printf 'REPO_ROOT=%s\n' "$repo_root"
  printf 'REPO_KEY=%s\n' "$(solum_repo_key "$repo_root")"
  printf 'RUNTIME_DIR=%s\n' "$runtime_dir"
  printf 'CURRENT_MISSION=%s/CURRENT_MISSION.md\n' "$runtime_dir"
  printf 'LAST_HANDOFF=%s/LAST_HANDOFF.md\n' "$runtime_dir"
  printf 'START_PACK=%s/START_PACK.md\n' "$runtime_dir"
  printf 'DIRTY_SIDECAR=%s/START_PACK_DIRTY_FILES.txt\n' "$runtime_dir"
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  set -euo pipefail
  candidate=${1:-$(git rev-parse --show-toplevel 2>/dev/null || true)}
  repo_root=$(solum_canonical_repo_root "$candidate") || {
    printf 'ERROR: repository path required\n' >&2
    exit 2
  }
  solum_print_runtime_paths "$repo_root"
fi

