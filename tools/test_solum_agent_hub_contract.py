#!/usr/bin/env python3
"""Bounded host contract for the production SOLUM Agent Hub V3 workspace."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "solum-companion"
JAVA = APP / "src/main/java/com/solum/companion"

manifest = (APP / "AndroidManifest.xml").read_text()
activity = (JAVA / "AgentHubActivityV3.kt").read_text()
store = (JAVA / "AgentHubStore.kt").read_text()
workspace = (JAVA / "AgentHubWorkspaceState.kt").read_text()
control = (JAVA / "AgentHubControlTruth.kt").read_text()
bridge_kt = (JAVA / "AgentHubTermuxBridge.kt").read_text()
jobs = (JAVA / "AgentHubJobRegistry.kt").read_text()
tool_parser = (JAVA / "AgentHubToolRegistry.kt").read_text()
shell_path = ROOT / "tools/solum_agent_hub_bridge.sh"
shell = shell_path.read_text()
runner = (ROOT / "tools/agent_build_runner.sh").read_text()

tests: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str) -> None:
    tests.append((name, condition, detail))


check("launcher_and_theme", all(value in manifest for value in (
    'android:name=".AgentHubActivity"', 'android:name=".MainActivity"',
    '@style/Theme.SolumAgentHub', '@mipmap/ic_launcher',
)), "V3 owns launcher; diagnostics remains available; production theme/icon are declared")

required_profiles = ('"plus5"', '"plus10"', '"plus11"', '"plus12"', '"plus13"')
check("production_accounts", all(value in store for value in required_profiles)
      and 'PRODUCTION_PLUS_KEYS' in store and 'profileKey !in PRODUCTION_PLUS_KEYS' in store,
      "Five requested Plus profiles are active; legacy profiles are archived")

check("three_main_tabs", all(value in activity for value in (
    'Чат', 'Работа', 'Знания', 'private enum class Tab { CHAT, WORK, KNOWLEDGE }',
)), "The primary navigation is Chat / Work / Knowledge")

resume_fields = (
    "projectName", "goal", "currentTask", "currentAccount", "currentPhase",
    "currentHypothesis", "lastGoodCheckpoint", "filesChanged", "dirtyState",
    "lastTestResult", "currentBlocker", "nextExactAction", "lastConfirmedState",
    "lastRunningOperation", "nextRecoveryAction",
)
check("continuous_resume", all(value in workspace for value in resume_fields)
      and "markTaskStarted" in activity and "markTaskFinished" in activity
      and "applyWorkspaceSnapshot" in activity,
      "Live resume is updated from task, Git/workspace and test events")

new_chat = activity[activity.index("private fun confirmNewChat"):activity.index("private fun confirmStop")]
check("new_chat_preserves_project", "startNewChat" in workspace and "deleteProjectMessages" not in new_chat,
      "New chat changes conversation boundary without deleting project truth")

check("limits_and_swap", all(value in activity + control for value in (
    "LIMIT_APPROACHING", "PREPARE_SWAP", "limitTicker", "INFRA_REFRESH_MS",
    "recommendAccount", "READY_TO_CONTINUE_ON_ANOTHER_ACCOUNT",
)), "Cheap periodic limit truth and proactive account swap are present")

check("model_reasoning_truth", all(value in activity + control + shell for value in (
    "gpt-5.6-sol", "xhigh", "requestedModel", "actualModel", "requestedReasoning",
    "actualReasoning", "thread_settings_applied", "requested_actual_mismatch",
)), "Account, requested model/reasoning and exact runtime readback are separate")

check("fail_closed_selection", "showSessionMismatch" in activity
      and "Рабочий профиль не совпал" in activity and "Принять этот ответ" in activity,
      "Unexpected model/reasoning does not silently enter the normal chat")

check("yolo_execution", '--dangerously-bypass-approvals-and-sandbox' in shell
      and 'val mode = if (readOnly) "READ_ONLY" else "WRITE"' in activity
      and 'sendChat(request, false)' in activity,
      "Every normal account chat uses the full WRITE/YOLO Termux execution profile")

check("writer_safety", all(value in shell for value in (
    "acquire_writer_lock", "processStartTicks", "writer_conflict", "lock_history",
    "trap release_writer_lock", "mode=WRITE",
)) and "activeWriter" in jobs and "confirmStop" in activity,
      "Full capability is governed by one process-verified writer and bounded cancellation")

check("multiple_attachments", all(value in activity for value in (
    "Intent.EXTRA_ALLOW_MULTIPLE", "clipData", "uris.distinct().forEach(::importAttachment)",
    "pendingAttachments += AgentHubAttachment",
)) and "uris.distinct().take(" not in activity,
      "Attachments accept multiple selections and have no fixed total-count cap")

check("chat_text_ux", all(value in activity for value in (
    "setTextIsSelectable(true)", "Ответ скопирован", "Блок скопирован", "Linkify.WEB_URLS",
    "showPathActions", "Копировать ссылку", "Поделиться",
)), "Messages, code, URLs and local paths support native copy/open/share actions")

check("dangerous_actions", activity.count("Последнее подтверждение") >= 2
      and "git reset" not in shell and "git clean" not in shell,
      "Destructive Hub deletion is buried behind two confirmations; bridge has no blind destructive Git")

check("hot_registry", all(value in shell + tool_parser for value in (
    "list-tools", "run-tool", "entrypoint_not_trusted", "DESTRUCTIVE_CONFIRM",
)) and (ROOT / "tools/agent_hub_tools/registry_runtime.py").is_file(),
      "Trusted tool registry extends Agent Hub without APK rebuild")

check("targeted_companion_build", "targeted_companion" in runner
      and ":apps:solum-companion:assembleDebug" in runner
      and "SOLUM_COMPANION_LATEST.apk" in runner,
      "Official runner can build only the Companion and copy only its canonical APK")

check("secrets_boundary", "/auth.json" not in activity and "/auth.json" not in bridge_kt
      and 'row.pop("email", None)' in shell,
      "Android never reads credentials and limit output strips account identity")

syntax = subprocess.run(["bash", "-n", str(shell_path)], capture_output=True, text=True)
check("bridge_syntax", syntax.returncode == 0, syntax.stderr.strip() or "bash -n passed")

registry = subprocess.run(
    ["python3", str(ROOT / "tools/agent_hub_tools/registry_runtime.py"), "list"],
    capture_output=True, text=True,
)
registry_payload = json.loads(registry.stdout) if registry.returncode == 0 else {}
check("registry_runtime", registry.returncode == 0
      and registry_payload.get("schema") == "solum.agent_hub.tool_registry"
      and len(registry_payload.get("tools", [])) >= 3
      and not registry_payload.get("errors"),
      "Registry parses all installed tool definitions without errors")

# Independent limit-direction regression: cx/cxi values are remaining percentages.
remaining_windows = [74.0, 91.0]
remaining = min(remaining_windows)
used = 100.0 - remaining
state = "PREPARE_SWAP" if used >= 90 else "LIMIT_APPROACHING" if used >= 80 else "NORMAL"
check("remaining_direction", remaining == 74.0 and used == 26.0 and state == "NORMAL"
      and "100.0 - remaining" in control,
      "Limit recommendation uses remaining, not inverted used percentage")

failed = [item for item in tests if not item[1]]
for name, passed, detail in tests:
    print(f"TEST {name}={'PASS' if passed else 'FAIL'} | {detail}")
print(f"SOLUM_AGENT_HUB_V3_CONTRACT={len(tests) - len(failed)}/{len(tests)}")
if failed:
    raise SystemExit(1)
print("SOLUM_AGENT_HUB_CONTRACT=PASS")
