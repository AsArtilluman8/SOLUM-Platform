#!/usr/bin/env python3
"""Generate a small repository-scoped resume capsule for all cx accounts."""
from __future__ import annotations

from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MAX_CAPSULE_BYTES = 16 * 1024
ALLOWED_EVENT_KEYS = {
    "eventType", "status", "phase", "resultPath", "firstFailedGate",
    "lastTestResult", "currentBlocker", "nextExactAction",
}


def _run(*command: str) -> str:
    result = subprocess.run(
        command, cwd=ROOT, text=True, capture_output=True, check=False
    )
    return result.stdout.strip()


def _runtime_dir() -> Path:
    output = _run("bash", ".codex/harness_v2/tools/runtime_paths.sh")
    values = dict(
        line.split("=", 1) for line in output.splitlines() if "=" in line
    )
    mission = values.get("CURRENT_MISSION")
    if not mission:
        raise RuntimeError("RUNTIME_PATH_UNAVAILABLE")
    return Path(mission).parent


def _section(text: str, name: str, limit: int) -> str:
    marker = "## " + name
    if marker not in text:
        return "UNKNOWN"
    tail = text.split(marker, 1)[1]
    body = tail.split("\n## ", 1)[0].strip()
    return body[:limit] or "UNKNOWN"


def _one_line_section(text: str, name: str, limit: int = 300) -> str:
    value = _section(text, name, limit).replace(chr(96), "").strip()
    return " ".join(value.split())[:limit] or "UNKNOWN"


def _dirty_truth() -> dict[str, Any]:
    result = subprocess.run(
        ["git", "status", "--short"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    raw = result.stdout.rstrip("\n")
    lines = [line for line in raw.splitlines() if line.strip()]
    groups: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    for line in lines:
        kinds[line[:2]] += 1
        path = line[3:].split(" -> ")[-1]
        groups[path.split("/", 1)[0]] += 1
    return {
        "count": len(lines),
        "digestSha256": hashlib.sha256(raw.encode()).hexdigest(),
        "topLevelGroups": dict(sorted(groups.items())),
        "statusKinds": dict(sorted(kinds.items())),
        "bounded": True,
    }


def build_state(event: dict[str, Any] | None = None) -> dict[str, Any]:
    runtime = _runtime_dir()
    mission_text = (runtime / "CURRENT_MISSION.md").read_text()
    handoff_text = (runtime / "LAST_HANDOFF.md").read_text()
    safe_event = {}
    for key, value in (event or {}).items():
        if key in ALLOWED_EVENT_KEYS:
            safe_event[key] = str(value)[:1000]
    state = {
        "schema": "solum.live-resume/v1",
        "scope": "REPOSITORY",
        "accountIndependent": True,
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "repository": str(ROOT),
        "branch": _run("git", "branch", "--show-current") or "UNKNOWN",
        "head": _run("git", "rev-parse", "HEAD") or "UNKNOWN",
        "dirty": _dirty_truth(),
        "mission": {
            "name": _one_line_section(mission_text, "MISSION"),
            "mode": _one_line_section(mission_text, "MODE"),
            "goal": _section(mission_text, "GOAL", 1200),
            "currentState": _section(mission_text, "CURRENT_STATE", 2000),
            "checkpoint": _section(mission_text, "CHECKPOINT", 1200),
            "nextExactAction": _one_line_section(
                mission_text, "NEXT_ACTION", 1200
            ),
        },
        "handoff": {
            "proven": _section(handoff_text, "WHAT WAS PROVEN", 1800),
            "knownProblems": _section(handoff_text, "KNOWN PROBLEMS", 1800),
            "nextExactAction": _section(
                handoff_text, "NEXT EXACT ACTION", 1200
            ),
        },
        "lastEvent": safe_event,
        "startupPolicy": {
            "read": [
                "AGENTS.md",
                "CURRENT_PROJECT_TRUTH",
                "LIVE_RESUME_STATE",
            ],
            "skills": "LAZY_TRIGGER_ONLY",
            "deepKb": "ONLY_IF_CURRENT_TASK_REQUIRES",
            "history": "NOT_LOADED_BY_DEFAULT",
        },
    }
    encoded = json.dumps(state, ensure_ascii=False, sort_keys=True).encode()
    if len(encoded) > MAX_CAPSULE_BYTES:
        raise RuntimeError("CAPSULE_SIZE_LIMIT")
    return state


def write_state(event: dict[str, Any] | None = None) -> Path:
    runtime = _runtime_dir()
    target = runtime / "LIVE_RESUME_STATE.json"
    temporary = target.with_suffix(".tmp")
    payload = build_state(event)
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    if temporary.stat().st_size > MAX_CAPSULE_BYTES:
        temporary.unlink()
        raise RuntimeError("CAPSULE_SIZE_LIMIT")
    temporary.replace(target)
    return target


def main() -> int:
    arguments = (
        json.loads(sys.argv[2])
        if len(sys.argv) == 3 and sys.argv[1] == "--json"
        else {}
    )
    event = arguments.get("event", {})
    if not isinstance(event, dict):
        return 2
    try:
        target = write_state(event)
        print(json.dumps({
            "status": "PASS",
            "path": str(target),
            "bytes": target.stat().st_size,
            "accountIndependent": True,
            "skills": "LAZY_TRIGGER_ONLY",
        }, ensure_ascii=False))
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({
            "status": "ERROR",
            "owner": "SolumLiveResumeState",
            "reasonCode": str(error),
            "inputState": "repository mission/git truth",
            "expected": "atomic capsule <=16384 bytes",
            "actual": "capsule not published",
            "actionTaken": "previous capsule preserved",
        }, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
