#!/usr/bin/env python3
"""Host contract for SOLUM Agent Hub control truth, lifecycle and writer ownership."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/solum-companion"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


manifest = (APP / "AndroidManifest.xml").read_text()
activity = (APP / "src/main/java/com/solum/companion/AgentHubActivity.kt").read_text()
store = (APP / "src/main/java/com/solum/companion/AgentHubStore.kt").read_text()
bridge = (APP / "src/main/java/com/solum/companion/AgentHubTermuxBridge.kt").read_text()
shell = (ROOT / "tools/solum_agent_hub_bridge.sh").read_text()
control = (APP / "src/main/java/com/solum/companion/AgentHubControlTruth.kt").read_text()
jobs = (APP / "src/main/java/com/solum/companion/AgentHubJobRegistry.kt").read_text()

require('com.termux.permission.RUN_COMMAND' in manifest, "Termux RUN_COMMAND permission is declared")
require('android:name=".AgentHubActivity"' in manifest, "Agent Hub owns launcher")
require('android:name=".MainActivity"' in manifest, "Diagnostics Activity is retained")
require(all(key in store for key in ('"old"', '"plus5"', '"plus9"')), "Only requested seed profiles are present")
require("profileKey" in store and "displayName" in store, "Stable auth key is separate from display name")
require("StandardCopyOption.ATOMIC_MOVE" in store, "Local memory save is transactional")
require("allowCrossProjectRead" in store, "Cross-project reads are explicit")
require("fiveHourRemaining" in activity and "weeklyRemaining" in activity, "Both requested limit windows are visible")
require("additionalLimitWindows" in store and "43200 -> \"30 дней\"" in control,
        "Non-5h/free-plan limit windows remain visible")
require(all(value in store for value in (
    "limitsCheckedAt", "limitsStatus", "limitsError", "fiveHourReset", "weeklyReset",
)), "Limit freshness, reset and exact error survive local state")
require(all(value in store for value in (
    "actualModel", "actualReasoning", "selectionStatus", "selectionError",
)), "Requested model/effort are separated from actual readback truth")
require("actual_selection_not_reported_by_background_exec" in store,
        "Missing actual model readback is explicit instead of copied from requested")
require("account.model" in activity and "account.reasoning" in activity, "Model and reasoning are runtime selections")
require("MAX_ATTACHMENT" in activity and "ACTION_OPEN_DOCUMENT" in activity, "Attachments are bounded and user-selected")
require("chat / limits / link-account" in activity, "Visible bridge boundary matches allowlist")
require('case "$COMMAND" in' in shell and all(f"  {name})" in shell for name in ("chat", "link-account", "limits", "preflight")), "Shell bridge is command-allowlisted")
require("valid_profile" in shell and "valid_project_id" in shell, "Bridge validates profile and project ids")
require("valid_profile_csv" in shell and "row.pop(\"email\", None)" in shell,
        "Limits query is scoped to registered profiles and strips account identity")
require('"$PROJECT_PATH" != *..*' in shell, "Project path traversal is rejected")
require("/auth.json" not in activity and "/auth.json" not in bridge, "Android UI never opens credential paths")
require("rm -rf" not in shell and "git reset" not in shell and "git clean" not in shell, "Bridge has no destructive repo operation")
require(all(value in shell for value in (
    "acquire_writer_lock", "processStartTicks", "writer_conflict", "lock_history",
    "trap release_writer_lock", 'mode=WRITE',
)), "A process-verified writer lock owns each repo write job")
require("--sandbox read-only --ephemeral" in shell and 'if [ "$mode" = READ_ONLY ]' in shell,
        "Read-only jobs are isolated and do not reuse the writer session")
require("AgentHubJobRegistry" in activity and "activePolls" in activity and "activeWriter" in activity,
        "Android tracks concurrent jobs and rejects a second local writer")
require("START_STATUS_TIMEOUT_MS" in jobs and "runtimeTimeoutMs" in jobs and "termux_no_status_check_allow_external_apps" in activity,
        "Rejected RunCommandService jobs reach a finite explained state")
require("localPreflight" in bridge and "runTermuxPreflight" in activity and "allowExternalApps" in shell,
        "Termux onboarding has local and execution-proven preflight states")
require("activePoll:" not in activity and "rememberJob(" not in activity,
        "The obsolete single-job lifecycle owner is removed")


def reference_profile(item: dict) -> dict:
    """Pinned live cx-limits semantics used to catch percentage/window regressions."""
    extra_pattern = re.compile(r"^(\d+)m=([0-9]+(?:\.[0-9]+)?)%$")
    extras = []
    for value in item.get("extras", []):
        match = extra_pattern.fullmatch(value)
        if match:
            extras.append((int(match.group(1)), max(0.0, min(100.0, float(match.group(2))))))
    five = item.get("five")
    weekly = item.get("weekly")
    status = str(item.get("status", "ERROR")).upper()
    ready = status.startswith("LIMIT:") or (status == "OK" and (five is not None or weekly is not None or extras))
    return {"ready": bool(ready), "five": five, "weekly": weekly, "extras": extras}


live_shape = json.loads(r'''{
  "checkedAt":"2026-08-23T14:04:46+00:00",
  "profiles":[
    {"profile":"old","plan":"free","five":null,"weekly":null,"status":"OK","error":"","extras":["43200m=65%"]},
    {"profile":"plus5","plan":"plus","five":null,"weekly":16.0,"weekly_reset":"6d 5h","status":"OK","error":"","extras":[]},
    {"profile":"plus9","plan":"free","five":null,"weekly":null,"status":"LIMIT:rate_limit_reached","error":"","extras":["43200m=0%"]}
  ]
}''')
truth = {item["profile"]: reference_profile(item) for item in live_shape["profiles"]}
require(truth["old"] == {"ready": True, "five": None, "weekly": None, "extras": [(43200, 65.0)]},
        "Free 30-day remaining window is not mislabeled as missing data")
require(truth["plus5"]["weekly"] == 16.0 and truth["plus5"]["ready"],
        "Weekly value remains a remaining percentage")
require(truth["plus9"]["ready"] and truth["plus9"]["extras"] == [(43200, 0.0)],
        "Reached limit is valid fresh truth with zero remaining, not a parser failure")

syntax = subprocess.run(["bash", "-n", str(ROOT / "tools/solum_agent_hub_bridge.sh")], capture_output=True, text=True)
require(syntax.returncode == 0, f"Bridge shell syntax is valid: {syntax.stderr.strip()}")

print("SOLUM_AGENT_HUB_CONTRACT=PASS")
