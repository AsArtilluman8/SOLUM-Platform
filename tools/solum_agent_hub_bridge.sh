#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

COMMAND="${1:-}"
shift || true

SHARED_ROOT="/storage/emulated/0/SOLUMCreative/agent_hub/runtime"
PROOT="/data/data/com.termux/files/usr/bin/proot-distro"
TERMUX_HOME="/data/data/com.termux/files/home"
mkdir -p "$SHARED_ROOT"/{requests,results,status,logs,locks,lock_history,session,workspace,pids,tools}

ACTIVE_WRITER_LOCK=""

valid_job() { [[ "${1:-}" =~ ^[A-Za-z0-9_-]{8,96}$ ]]; }
valid_profile() { [[ "${1:-}" == old || "${1:-}" == plus || "${1:-}" =~ ^plus[1-9][0-9]*$ ]]; }
valid_project_id() { [[ "${1:-}" =~ ^project-[A-Za-z0-9-]{1,96}$ ]]; }
valid_mode() { [[ "${1:-}" == WRITE || "${1:-}" == READ_ONLY ]]; }
valid_profile_csv() { [[ "${1:-}" =~ ^(old|plus|plus[1-9][0-9]*)(,(old|plus|plus[1-9][0-9]*))*$ ]]; }
valid_conversation_id() { [[ "${1:-}" =~ ^chat-[A-Za-z0-9-]{8,96}$ ]]; }
valid_tool_id() { [[ "${1:-}" =~ ^[a-z][a-z0-9-]{2,47}$ ]]; }

profile_home() {
  case "${1:-}" in
    old) printf '%s\n' /root/.codex ;;
    plus) printf '%s\n' /root/.codex-plus ;;
    plus[1-9][0-9]*) printf '/root/.codex-%s\n' "$1" ;;
    *) return 1 ;;
  esac
}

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

write_workspace_snapshot() {
  local project_id="$1" project_path="$2" operation="${3:-}" last_result="${4:-}"
  run_ubuntu python3 - "$project_id" "$project_path" "$operation" "$last_result" <<'PY'
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

project_id, project_path, operation, last_result = sys.argv[1:]
shared = pathlib.Path("/mnt/shared/SOLUMCreative/agent_hub/runtime/workspace")
shared.mkdir(parents=True, exist_ok=True)

def git(*args):
    result = subprocess.run(["git", "-C", project_path, *args], text=True, capture_output=True)
    return result.returncode, result.stdout.strip()

head_code, head = git("rev-parse", "HEAD")
branch_code, branch = git("branch", "--show-current")
status_code, status = git("status", "--short", "--untracked-files=normal")
files = []
if status_code == 0:
    files = [line[3:][:320] for line in status.splitlines() if len(line) >= 4][:60]
dirty_state = "UNKNOWN" if status_code else ("DIRTY:" + str(len(files)) if files else "CLEAN")
next_action = ""
for line in last_result.splitlines():
    match = re.match(r"(?i)^NEXT(?:_EXACT)?_ACTION\s*[:=]\s*(.+)$", line.strip())
    if match:
        next_action = match.group(1)[:1000]
        break
payload = {
    "schema": "solum.agent_hub.workspace_snapshot",
    "schemaVersion": 1,
    "checkedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "branch": branch if branch_code == 0 else "UNKNOWN",
    "head": head if head_code == 0 else "UNKNOWN",
    "checkpoint": ((branch + "@" + head[:12]) if head_code == branch_code == 0 else "UNKNOWN"),
    "dirtyState": dirty_state,
    "filesChanged": files,
    "lastConfirmedState": "OPERATION_FINISHED" if last_result else "WORKSPACE_CAPTURED",
    "lastRunningOperation": operation,
    "lastTestResult": last_result[-1200:],
    "blocker": "",
    "nextExactAction": next_action,
    "nextRecoveryAction": "Verify branch, HEAD, dirty state and the last operation before continuing.",
}
target = shared / (project_id + ".json")
temporary = target.with_suffix(".tmp")
temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
temporary.replace(target)
PY
}

case "$COMMAND" in
  chat)
    JOB="${1:-}"; PROFILE="${2:-}"; PROJECT_ID="${3:-}"
    PROJECT_PATH="${4:-}"; MODEL="${5:-default}"; REASONING="${6:-medium}"
    MODE="${7:-WRITE}"; CONVERSATION_ID="${8:-}"
    valid_job "$JOB" || exit 2
    valid_profile "$PROFILE" || fail_job "$JOB" "invalid_profile"
    valid_project_id "$PROJECT_ID" || fail_job "$JOB" "invalid_project_id"
    [[ "$PROJECT_PATH" == /mnt/termux-home/* && "$PROJECT_PATH" != *..* && "$PROJECT_PATH" != *$'\n'* ]] \
      || fail_job "$JOB" "project_path_not_allowlisted"
    [[ "$MODEL" == default || "$MODEL" =~ ^[A-Za-z0-9._-]{2,96}$ ]] || fail_job "$JOB" "invalid_model"
    [[ "$REASONING" =~ ^(auto|low|medium|high|xhigh|max|ultra)$ ]] || fail_job "$JOB" "invalid_reasoning"
    valid_mode "$MODE" || fail_job "$JOB" "invalid_job_mode"
    valid_conversation_id "$CONVERSATION_ID" || fail_job "$JOB" "invalid_conversation_id"
    if [[ "$MODE" == WRITE ]]; then
      acquire_writer_lock "$JOB" "$PROFILE" "$PROJECT_ID" "$PROJECT_PATH"
    fi
    write_status "$JOB" RUNNING
    run_ubuntu bash -lc '
      set -Eeuo pipefail
      job="$1" profile="$2" project_id="$3" project_path="$4" model="$5" reasoning="$6" mode="$7" conversation_id="$8"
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
      session_file="$session_dir/$conversation_id.$profile.txt"
      truth="/mnt/shared/SOLUMCreative/agent_hub/runtime/session/$job.json"
      mkdir -p "$session_dir" "$(dirname "$result")" "$(dirname "$log")"
      test -s "$request" || { printf "request_missing\n" > "$result"; printf "FAILED:request_missing\n" > "$status"; exit 23; }
      test -d "$project_path" || { printf "project_missing:%s\n" "$project_path" > "$result"; printf "FAILED:project_missing\n" > "$status"; exit 24; }
      test -s "$home/auth.json" || { printf "account_not_linked:%s\n" "$profile" > "$result"; printf "FAILED:account_not_linked\n" > "$status"; exit 25; }
      python3 - "$home/models_cache.json" "$model" "$reasoning" <<"PY" || {
import json, pathlib, sys
path, model, reasoning = sys.argv[1:]
root = json.loads(pathlib.Path(path).read_text())
models = {item.get("slug"): [level.get("effort") for level in item.get("supported_reasoning_levels", [])] for item in root.get("models", [])}
if model not in models:
    raise SystemExit(31)
if reasoning not in models[model]:
    raise SystemExit(32)
PY
        code=$?
        reason=model_not_available
        [ "$code" -eq 32 ] && reason=reasoning_level_unavailable
        printf "%s:%s/%s\n" "$reason" "$model" "$reasoning" > "$result"
        printf "FAILED:%s\n" "$reason" > "$status"
        exit "$code"
      }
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
      python3 - "$log" "$session_file" "$home" "$profile" "$model" "$reasoning" "$truth" <<"PY"
import json, pathlib, sys
log, target = map(pathlib.Path, sys.argv[1:3])
home = pathlib.Path(sys.argv[3])
profile, requested_model, requested_reasoning = sys.argv[4:7]
truth = pathlib.Path(sys.argv[7])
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
actual_model = None
actual_reasoning = None
if thread:
    matches = sorted(
        (home / "sessions").rglob("*" + thread + "*.jsonl"),
        key=lambda item: item.stat().st_mtime_ns,
    )
    if matches:
        for line in matches[-1].read_text(errors="replace").splitlines():
            try: item = json.loads(line)
            except Exception: continue
            payload = item.get("payload", {})
            if payload.get("type") == "thread_settings_applied":
                settings = payload.get("thread_settings", {})
                actual_model = settings.get("model") or actual_model
                actual_reasoning = settings.get("reasoning_effort") or actual_reasoning
            if item.get("type") == "turn_context":
                actual_model = payload.get("model") or actual_model
exact = actual_model == requested_model and actual_reasoning == requested_reasoning
payload = {
    "schema": "solum.agent_hub.session_truth",
    "schemaVersion": 1,
    "timestamp": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
    "account": profile,
    "requestedModel": requested_model,
    "actualModel": actual_model,
    "requestedReasoning": requested_reasoning,
    "actualReasoning": actual_reasoning,
    "health": "OK" if exact else "ERROR",
    "reasonCode": None if exact else ("session_readback_missing" if not actual_model or not actual_reasoning else "requested_actual_mismatch"),
}
truth.parent.mkdir(parents=True, exist_ok=True)
temp = truth.with_suffix(".tmp")
temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
temp.replace(truth)
PY
      mv -f "$result.tmp" "$result"
      printf "DONE\n" > "$status"
    ' bash "$JOB" "$PROFILE" "$PROJECT_ID" "$PROJECT_PATH" "$MODEL" "$REASONING" "$MODE" "$CONVERSATION_ID" \
      || true
    if [[ -f "$SHARED_ROOT/results/$JOB.txt" ]]; then
      write_workspace_snapshot "$PROJECT_ID" "$PROJECT_PATH" "chat:$JOB" "$(tail -c 1200 "$SHARED_ROOT/results/$JOB.txt" 2>/dev/null || true)" || true
    fi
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

  capabilities)
    JOB="${1:-}"; PROFILES_CSV="${2:-}"
    valid_job "$JOB" || exit 2
    valid_profile_csv "$PROFILES_CSV" || fail_job "$JOB" "invalid_profile_list"
    write_status "$JOB" RUNNING
    run_ubuntu python3 - "$PROFILES_CSV" > "$SHARED_ROOT/results/$JOB.txt.tmp" <<'PY'
import datetime as dt
import json
import pathlib
import sys

profiles = sys.argv[1].split(",")
rows = []
for profile in profiles:
    home = pathlib.Path("/root/.codex-" + profile)
    cache = home / "models_cache.json"
    auth = home / "auth.json"
    row = {"profile": profile, "status": "ERROR", "models": {}, "error": None}
    try:
        if not auth.is_file():
            raise RuntimeError("account_auth_failed")
        data = json.loads(cache.read_text())
        row["models"] = {
            item["slug"]: [level["effort"] for level in item.get("supported_reasoning_levels", []) if level.get("effort")]
            for item in data.get("models", [])
            if item.get("slug")
        }
        if not row["models"]:
            raise RuntimeError("models_cache_empty")
        row["status"] = "READY"
    except Exception as error:
        row["error"] = str(error)[:180]
    rows.append(row)
print(json.dumps({
    "schema": "solum.agent_hub.capabilities",
    "schemaVersion": 1,
    "checkedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "profiles": rows,
}, ensure_ascii=False, indent=2))
PY
    code=$?
    if [[ "$code" -eq 0 ]]; then
      mv -f "$SHARED_ROOT/results/$JOB.txt.tmp" "$SHARED_ROOT/results/$JOB.txt"
      write_status "$JOB" DONE
    else
      rm -f "$SHARED_ROOT/results/$JOB.txt.tmp"
      fail_job "$JOB" "cxi_capabilities_read_failed"
    fi
    ;;

  workspace-snapshot)
    JOB="${1:-}"; PROJECT_ID="${2:-}"; PROJECT_PATH="${3:-}"
    valid_job "$JOB" || exit 2
    valid_project_id "$PROJECT_ID" || fail_job "$JOB" "invalid_project_id"
    [[ "$PROJECT_PATH" == /mnt/termux-home/* && "$PROJECT_PATH" != *..* && "$PROJECT_PATH" != *$'\n'* ]] \
      || fail_job "$JOB" "project_path_not_allowlisted"
    write_status "$JOB" RUNNING
    if write_workspace_snapshot "$PROJECT_ID" "$PROJECT_PATH" "" ""; then
      cp "$SHARED_ROOT/workspace/$PROJECT_ID.json" "$SHARED_ROOT/results/$JOB.txt"
      write_status "$JOB" DONE
    else
      fail_job "$JOB" "workspace_snapshot_failed"
    fi
    ;;

  environment-capabilities)
    JOB="${1:-}"
    valid_job "$JOB" || exit 2
    write_status "$JOB" RUNNING
    run_ubuntu python3 - > "$SHARED_ROOT/results/$JOB.txt.tmp" <<'PY'
import datetime as dt
import json
import os
import pathlib
import shutil

repo = pathlib.Path("/mnt/termux-home/SOLUM-P63-INTENSITY-TEST")
shared = pathlib.Path("/mnt/shared")
checks = {
    "TERMUX_EXEC": ("READY" if pathlib.Path("/data/data/com.termux/files/usr/bin/proot-distro").exists() else "UNAVAILABLE"),
    "FILESYSTEM": ("READY" if os.access(repo, os.R_OK | os.W_OK) else "UNAVAILABLE"),
    "NETWORK": ("AVAILABLE_UNVERIFIED" if shutil.which("curl") or shutil.which("python3") else "UNAVAILABLE"),
    "DOWNLOAD": ("READY" if os.access(shared / "Download", os.R_OK | os.W_OK) else "UNAVAILABLE"),
    "ANDROID_STORAGE": ("READY" if os.access(shared, os.R_OK) else "UNAVAILABLE"),
    "SAF": "OWNED_BY_ANDROID_UI",
    "GRADLE": ("READY" if shutil.which("gradle") or (repo / "gradlew").exists() else "UNAVAILABLE"),
    "GIT": ("READY" if shutil.which("git") and (repo / ".git").exists() else "UNAVAILABLE"),
    "DEVICE_TWIN": ("READY" if (repo / "tools/device_reality_lab/run_solum_autonomous_device_twin.sh").exists() else "UNAVAILABLE"),
    "LOGCAT": ("READY" if shutil.which("logcat") else "UNAVAILABLE"),
    "CX_CXI": ("READY" if pathlib.Path("/root/.local/bin/cxi").exists() and pathlib.Path("/root/.local/bin/cx-limits").exists() else "UNAVAILABLE"),
    "APK_BUILD": ("READY" if (repo / "tools/agent_build_runner.sh").exists() else "UNAVAILABLE"),
}
print(json.dumps({
    "schema": "solum.agent_hub.environment_capabilities",
    "schemaVersion": 1,
    "checkedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "capabilities": checks,
    "policy": {
        "SAFE": "autonomous",
        "CAUTION": "bounded evidence and mission authority",
        "DANGEROUS": "explicit user confirmation",
    },
}, ensure_ascii=False, indent=2))
PY
    code=$?
    if [[ "$code" -eq 0 ]]; then
      mv -f "$SHARED_ROOT/results/$JOB.txt.tmp" "$SHARED_ROOT/results/$JOB.txt"
      write_status "$JOB" DONE
    else
      rm -f "$SHARED_ROOT/results/$JOB.txt.tmp"
      fail_job "$JOB" "environment_capability_probe_failed"
    fi
    ;;

  cancel-job)
    JOB="${1:-}"; TARGET_JOB="${2:-}"
    valid_job "$JOB" || exit 2
    valid_job "$TARGET_JOB" || fail_job "$JOB" "invalid_target_job"
    write_status "$JOB" RUNNING
    found=0
    for lock in "$SHARED_ROOT"/locks/*.lock; do
      [[ -d "$lock" ]] || continue
      [[ "$(sed -n 's/^job=//p' "$lock/meta" 2>/dev/null | head -1)" == "$TARGET_JOB" ]] || continue
      owner_pid="$(sed -n 's/^pid=//p' "$lock/meta" 2>/dev/null | head -1)"
      owner_start="$(sed -n 's/^processStartTicks=//p' "$lock/meta" 2>/dev/null | head -1)"
      actual_start="$(process_start_ticks "$owner_pid" 2>/dev/null || true)"
      if [[ "$owner_pid" =~ ^[0-9]+$ && "$owner_start" == "$actual_start" ]]; then
        pkill -TERM -P "$owner_pid" 2>/dev/null || true
        kill -TERM "$owner_pid" 2>/dev/null || true
        found=1
      fi
    done
    if [[ "$found" -eq 1 ]]; then
      printf 'user_cancelled:%s\n' "$TARGET_JOB" > "$SHARED_ROOT/results/$JOB.txt"
      write_status "$TARGET_JOB" "FAILED:user_cancelled"
      write_status "$JOB" DONE
    else
      fail_job "$JOB" "active_job_not_found"
    fi
    ;;

  list-tools)
    JOB="${1:-}"
    valid_job "$JOB" || exit 2
    write_status "$JOB" RUNNING
    if run_ubuntu python3 /mnt/termux-home/SOLUM-P63-INTENSITY-TEST/tools/agent_hub_tools/registry_runtime.py list \
        > "$SHARED_ROOT/results/$JOB.txt" 2> "$SHARED_ROOT/logs/$JOB.txt"; then
      write_status "$JOB" DONE
    else
      fail_job "$JOB" "tool_registry_invalid"
    fi
    ;;

  run-tool)
    JOB="${1:-}"; TOOL_ID="${2:-}"; ARGUMENTS_JSON="${3:-{}}"
    valid_job "$JOB" || exit 2
    valid_tool_id "$TOOL_ID" || fail_job "$JOB" "invalid_tool_id"
    [[ "${#ARGUMENTS_JSON}" -le 8192 && "$ARGUMENTS_JSON" != *$'\0'* ]] || fail_job "$JOB" "invalid_tool_arguments"
    write_status "$JOB" RUNNING
    if run_ubuntu python3 /mnt/termux-home/SOLUM-P63-INTENSITY-TEST/tools/agent_hub_tools/registry_runtime.py run \
        "$TOOL_ID" "$ARGUMENTS_JSON" > "$SHARED_ROOT/results/$JOB.txt" 2> "$SHARED_ROOT/logs/$JOB.txt"; then
      write_status "$JOB" DONE
    else
      code=$?
      printf 'tool_process_failed:%s\n' "$code" > "$SHARED_ROOT/results/$JOB.txt"
      write_status "$JOB" "FAILED:tool_process_failed"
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
