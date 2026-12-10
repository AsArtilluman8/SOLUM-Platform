#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

COMMAND="${1:-}"
shift || true

SHARED_ROOT="/storage/emulated/0/SOLUMCreative/agent_hub/runtime"
PROOT="/data/data/com.termux/files/usr/bin/proot-distro"
TERMUX_HOME="/data/data/com.termux/files/home"
mkdir -p "$SHARED_ROOT"/{requests,results,status,logs,locks,lock_history}

ACTIVE_WRITER_LOCK=""

valid_job() { [[ "${1:-}" =~ ^[A-Za-z0-9_-]{8,96}$ ]]; }
valid_profile() { [[ "${1:-}" == old || "${1:-}" == plus || "${1:-}" =~ ^plus[1-9][0-9]*$ ]]; }
valid_project_id() { [[ "${1:-}" =~ ^project-[A-Za-z0-9-]{1,96}$ ]]; }
valid_mode() { [[ "${1:-}" == WRITE || "${1:-}" == READ_ONLY ]]; }
valid_profile_csv() { [[ "${1:-}" =~ ^(old|plus|plus[1-9][0-9]*)(,(old|plus|plus[1-9][0-9]*))*$ ]]; }

write_status() {
  local job="$1" value="$2"
  printf '%s\n' "$value" > "$SHARED_ROOT/status/$job.txt.tmp"
  mv -f "$SHARED_ROOT/status/$job.txt.tmp" "$SHARED_ROOT/status/$job.txt"
}

fail_job() {
  local job="$1" reason="$2"
  printf '%s\n' "$reason" > "$SHARED_ROOT/results/$job.txt"
  write_status "$job" "FAILED:$reason"
  exit 1
}

process_start_ticks() {
  local pid="$1"
  [[ -r "/proc/$pid/stat" ]] || return 1
  awk '{print $22}' "/proc/$pid/stat" 2>/dev/null
}

release_writer_lock() {
  [[ -n "$ACTIVE_WRITER_LOCK" && -d "$ACTIVE_WRITER_LOCK" ]] || return 0
  local recorded_job
  recorded_job="$(sed -n 's/^job=//p' "$ACTIVE_WRITER_LOCK/meta" 2>/dev/null | head -1)"
  if [[ "$recorded_job" == "${JOB:-}" ]]; then
    rm -f "$ACTIVE_WRITER_LOCK/meta"
    rmdir "$ACTIVE_WRITER_LOCK" 2>/dev/null || true
  fi
  ACTIVE_WRITER_LOCK=""
}

acquire_writer_lock() {
  local job="$1" profile="$2" project_id="$3" project_path="$4"
  local key lock owner_pid owner_start actual_start stale
  key="$(printf '%s' "$project_path" | sha256sum | cut -d' ' -f1)"
  lock="$SHARED_ROOT/locks/$key.lock"
  if ! mkdir "$lock" 2>/dev/null; then
    owner_pid="$(sed -n 's/^pid=//p' "$lock/meta" 2>/dev/null | head -1)"
    owner_start="$(sed -n 's/^processStartTicks=//p' "$lock/meta" 2>/dev/null | head -1)"
    actual_start="$(process_start_ticks "$owner_pid" 2>/dev/null || true)"
    if [[ "$owner_pid" =~ ^[0-9]+$ && -n "$owner_start" && "$owner_start" == "$actual_start" ]]; then
      local owner_job
      owner_job="$(sed -n 's/^job=//p' "$lock/meta" 2>/dev/null | head -1)"
      fail_job "$job" "writer_conflict:${owner_job:-active_writer}"
    fi
    stale="$SHARED_ROOT/lock_history/${key}.stale.$(date +%s).$$"
    mv "$lock" "$stale" 2>/dev/null || fail_job "$job" "writer_lock_recovery_race"
    mkdir "$lock" 2>/dev/null || fail_job "$job" "writer_lock_acquire_race"
  fi
  ACTIVE_WRITER_LOCK="$lock"
  {
    printf 'job=%s\n' "$job"
    printf 'profile=%s\n' "$profile"
    printf 'project=%s\n' "$project_id"
    printf 'path=%s\n' "$project_path"
    printf 'pid=%s\n' "$$"
    printf 'processStartTicks=%s\n' "$(process_start_ticks "$$")"
    printf 'startedAt=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'mode=WRITE\n'
  } > "$lock/meta.tmp"
  mv -f "$lock/meta.tmp" "$lock/meta"
  trap release_writer_lock EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
}

run_ubuntu() {
  "$PROOT" login ubuntu \
    --shared-tmp \
    --bind "$TERMUX_HOME:/mnt/termux-home" \
    --bind /storage/emulated/0:/mnt/shared \
    -- "$@"
}

case "$COMMAND" in
  chat)
    JOB="${1:-}"; PROFILE="${2:-}"; PROJECT_ID="${3:-}"
    PROJECT_PATH="${4:-}"; MODEL="${5:-default}"; REASONING="${6:-medium}"
    MODE="${7:-WRITE}"
    valid_job "$JOB" || exit 2
    valid_profile "$PROFILE" || fail_job "$JOB" "invalid_profile"
    valid_project_id "$PROJECT_ID" || fail_job "$JOB" "invalid_project_id"
    [[ "$PROJECT_PATH" == /mnt/termux-home/* && "$PROJECT_PATH" != *..* && "$PROJECT_PATH" != *$'\n'* ]] \
      || fail_job "$JOB" "project_path_not_allowlisted"
    [[ "$MODEL" == default || "$MODEL" =~ ^[A-Za-z0-9._-]{2,96}$ ]] || fail_job "$JOB" "invalid_model"
    [[ "$REASONING" =~ ^(auto|low|medium|high|xhigh|max|ultra)$ ]] || fail_job "$JOB" "invalid_reasoning"
    valid_mode "$MODE" || fail_job "$JOB" "invalid_job_mode"
    if [[ "$MODE" == WRITE ]]; then
      acquire_writer_lock "$JOB" "$PROFILE" "$PROJECT_ID" "$PROJECT_PATH"
    fi
    write_status "$JOB" RUNNING
    run_ubuntu bash -lc '
      set -Eeuo pipefail
      job="$1" profile="$2" project_id="$3" project_path="$4" model="$5" reasoning="$6" mode="$7"
      case "$profile" in
        old) home=/root/.codex ;;
        plus) home=/root/.codex-plus ;;
        plus[1-9][0-9]*) home="/root/.codex-$profile" ;;
        *) exit 22 ;;
      esac
      request="/mnt/shared/SOLUMCreative/agent_hub/runtime/requests/$job.txt"
      result="/mnt/shared/SOLUMCreative/agent_hub/runtime/results/$job.txt"
      log="/mnt/shared/SOLUMCreative/agent_hub/runtime/logs/$job.txt"
      status="/mnt/shared/SOLUMCreative/agent_hub/runtime/status/$job.txt"
      session_dir="/mnt/shared/SOLUMCreative/agent_hub/projects/$project_id/sessions"
      session_file="$session_dir/$profile.txt"
      mkdir -p "$session_dir" "$(dirname "$result")" "$(dirname "$log")"
      test -s "$request" || { printf "request_missing\n" > "$result"; printf "FAILED:request_missing\n" > "$status"; exit 23; }
      test -d "$project_path" || { printf "project_missing:%s\n" "$project_path" > "$result"; printf "FAILED:project_missing\n" > "$status"; exit 24; }
      test -s "$home/auth.json" || { printf "account_not_linked:%s\n" "$profile" > "$result"; printf "FAILED:account_not_linked\n" > "$status"; exit 25; }
      cd "$project_path"
      common=(--json -o "$result.tmp")
      if [ "$mode" = READ_ONLY ]; then
        common+=(--sandbox read-only --ephemeral)
      else
        common+=(--dangerously-bypass-approvals-and-sandbox)
      fi
      if [ "$model" != default ]; then common+=(-m "$model"); fi
      if [ "$reasoning" != auto ]; then common+=(-c "model_reasoning_effort=\"$reasoning\""); fi
      set +e
      if [ "$mode" = READ_ONLY ]; then
        env CODEX_HOME="$home" codex exec "${common[@]}" - < "$request" > "$log.tmp" 2>&1
      elif [ -s "$session_file" ]; then
        session="$(head -1 "$session_file" | tr -cd "A-Za-z0-9_-" | head -c 96)"
        env CODEX_HOME="$home" codex exec resume "${common[@]}" "$session" - < "$request" > "$log.tmp" 2>&1
      else
        env CODEX_HOME="$home" codex exec "${common[@]}" - < "$request" > "$log.tmp" 2>&1
      fi
      code=$?
      set -e
      mv -f "$log.tmp" "$log"
      if [ "$code" -ne 0 ]; then
        test -s "$result.tmp" || tail -80 "$log" > "$result.tmp"
        mv -f "$result.tmp" "$result"
        printf "FAILED:codex_exit_%s\n" "$code" > "$status"
        exit "$code"
      fi
      if [ "$mode" = WRITE ]; then python3 - "$log" "$session_file" <<"PY"
import json, pathlib, sys
log, target = map(pathlib.Path, sys.argv[1:])
thread = None
for line in log.read_text(errors="replace").splitlines():
    try: item = json.loads(line)
    except Exception: continue
    stack = [item]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"thread_id", "threadId"} and isinstance(child, str): thread = child
                elif isinstance(child, (dict, list)): stack.append(child)
        elif isinstance(value, list): stack.extend(value)
if thread:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(thread + "\n")
    temp.replace(target)
PY
      fi
      mv -f "$result.tmp" "$result"
      printf "DONE\n" > "$status"
    ' bash "$JOB" "$PROFILE" "$PROJECT_ID" "$PROJECT_PATH" "$MODEL" "$REASONING" "$MODE" \
      || true
    ;;

  preflight)
    JOB="${1:-}"
    valid_job "$JOB" || exit 2
    write_status "$JOB" RUNNING
    [[ -x "$PROOT" ]] || fail_job "$JOB" "proot_distro_missing"
    if run_ubuntu bash -lc '
      test -x /root/.local/bin/cx-limits
      command -v codex >/dev/null
      test -d /mnt/termux-home/SOLUM-P63-INTENSITY-TEST
    '; then
      printf '%s\n' '{"schema":"solum.agent_hub.preflight","schemaVersion":1,"status":"READY","termuxRunCommand":"READY","allowExternalApps":"PROVEN_BY_EXECUTION","ubuntu":"READY","codex":"READY","cxLimits":"READY"}' \
        > "$SHARED_ROOT/results/$JOB.txt"
      write_status "$JOB" DONE
    else
      fail_job "$JOB" "ubuntu_or_codex_preflight_failed"
    fi
    ;;

  link-account)
    JOB="${1:-}"; PROFILE="${2:-}"
    valid_job "$JOB" || exit 2
    valid_profile "$PROFILE" || fail_job "$JOB" "invalid_profile"
    [[ "$PROFILE" =~ ^plus[1-9][0-9]*$ ]] || fail_job "$JOB" "new_profile_must_be_plusN"
    write_status "$JOB" RUNNING
    run_ubuntu bash -lc '
      set -Eeuo pipefail
      job="$1" profile="$2"
      log="/mnt/shared/SOLUMCreative/agent_hub/runtime/logs/$job.txt"
      result="/mnt/shared/SOLUMCreative/agent_hub/runtime/results/$job.txt"
      status="/mnt/shared/SOLUMCreative/agent_hub/runtime/status/$job.txt"
      home="/root/.codex-$profile"
      if [ -s "$home/auth.json" ]; then
        printf "already_linked:%s\n" "$profile" > "$result"
        printf "DONE\n" > "$status"
        exit 0
      fi
      set +e
      /root/.local/bin/cxi "$profile" --no-login > "$log" 2>&1
      prep=$?
      if [ "$prep" -ne 0 ] && [ ! -d "$home" ]; then
        tail -80 "$log" > "$result"
        printf "FAILED:profile_prepare_%s\n" "$prep" > "$status"
        exit "$prep"
      fi
      env CODEX_HOME="$home" codex login --device-auth >> "$log" 2>&1
      code=$?
      set -e
      if [ "$code" -eq 0 ] && [ -s "$home/auth.json" ]; then
        printf "linked:%s\n" "$profile" > "$result"
        printf "DONE\n" > "$status"
      else
        tail -80 "$log" > "$result"
        printf "FAILED:device_auth_%s\n" "$code" > "$status"
        exit "$code"
      fi
    ' bash "$JOB" "$PROFILE" || true
    ;;

  limits)
    JOB="${1:-}"; PROFILES_CSV="${2:-}"
    valid_job "$JOB" || exit 2
    valid_profile_csv "$PROFILES_CSV" || fail_job "$JOB" "invalid_profile_list"
    write_status "$JOB" RUNNING
    run_ubuntu bash -lc '
      set -Eeuo pipefail
      job="$1" profiles_csv="$2"
      result="/mnt/shared/SOLUMCreative/agent_hub/runtime/results/$job.txt"
      status="/mnt/shared/SOLUMCreative/agent_hub/runtime/status/$job.txt"
      log="/mnt/shared/SOLUMCreative/agent_hub/runtime/logs/$job.txt"
      set +e
      python3 - "$profiles_csv" > "$result.tmp" 2> "$log" <<"PY"
import concurrent.futures
import datetime as dt
import importlib.machinery
import importlib.util
import json
import pathlib
import sys
import time

profiles = sys.argv[1].split(",")
loader = importlib.machinery.SourceFileLoader("solum_cx_limits", "/root/.local/bin/cx-limits")
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)

def home_for(name):
    if name == "old": return pathlib.Path("/root/.codex")
    if name == "plus": return pathlib.Path("/root/.codex-plus")
    return pathlib.Path("/root/.codex-" + name)

started = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(profiles))) as pool:
    futures = {pool.submit(module.query_profile, (name, home_for(name)), False, 25.0): name for name in profiles}
    rows = {}
    for future in concurrent.futures.as_completed(futures):
        name = futures[future]
        try:
            row = future.result()
        except Exception as error:
            row = {"profile": name, "status": "ERROR", "error": str(error)[:180]}
        row.pop("email", None)
        rows[name] = row

print(json.dumps({
    "schema": "solum.agent_hub.limits",
    "schemaVersion": 1,
    "checkedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "elapsedSeconds": round(time.time() - started, 2),
    "profiles": [rows[name] for name in profiles],
}, ensure_ascii=False, indent=2))
PY
      code=$?
      set -e
      if [ "$code" -eq 0 ]; then mv -f "$result.tmp" "$result"; printf "DONE\n" > "$status";
      else tail -80 "$log" > "$result"; rm -f "$result.tmp"; printf "FAILED:limits_%s\n" "$code" > "$status"; fi
    ' bash "$JOB" "$PROFILES_CSV" || true
    ;;

  *)
    exit 2
    ;;
esac
