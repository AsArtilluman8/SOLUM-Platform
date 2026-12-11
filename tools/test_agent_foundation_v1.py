#!/usr/bin/env python3
"""Targeted host checks for registered retention and compact live resume."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile

from agent_hub_tools.artifact_retention import (
    RetentionError,
    apply_plan,
    register_artifact,
    retention_plan,
)
from agent_hub_tools.live_resume_state import MAX_CAPSULE_BYTES, write_state


ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, name: str) -> None:
    if not condition:
        raise AssertionError(name)


def retention_test() -> None:
    with tempfile.TemporaryDirectory(prefix="solum-retention-test-") as raw:
        root = Path(raw)
        runs = []
        for index in range(4):
            run = root / ("run_" + str(index))
            run.mkdir()
            (run / "raw.bin").write_bytes(bytes([index]) * 4096)
            if index == 0:
                (run / ".keep").write_text("pinned\n")
            register_artifact(
                run,
                "field_closed_loop",
                "PASS" if index != 1 else "FAIL",
                ["raw.bin"],
                {"index": index},
                allowed_root=root,
            )
            runs.append(run)
        unknown = root / "user_unknown"
        unknown.mkdir()
        (unknown / "valuable.txt").write_text("preserve\n")
        plan = retention_plan(
            root,
            "field_closed_loop",
            current=runs[-1],
            keep_last=2,
            max_bytes=1024 * 1024,
        )
        require(plan["unregisteredDirectoryCount"] == 1, "UNKNOWN_COUNT")
        require(plan["deleteBytes"] > 0, "DELETE_PLAN_EMPTY")
        dry = apply_plan(plan, confirmed=False)
        require(dry["mode"] == "DRY_RUN", "DRY_RUN_MODE")
        require(all(path.exists() for path in runs), "DRY_RUN_DELETED")
        applied = apply_plan(plan, confirmed=True)
        require(applied["mode"] == "APPLIED", "APPLY_MODE")
        require(runs[0].exists(), "PINNED_DELETED")
        require(runs[-1].exists(), "CURRENT_DELETED")
        require(unknown.exists(), "UNREGISTERED_DELETED")
        require(len(applied["deleted"]) == 1, "DELETE_COUNT")
        link = root / "run_link"
        link.symlink_to(runs[-1], target_is_directory=True)
        try:
            register_artifact(
                link, "field_closed_loop", "PASS", allowed_root=root
            )
        except RetentionError as error:
            require(str(error) == "CANDIDATE_SYMLINK", "SYMLINK_REASON")
        else:
            raise AssertionError("SYMLINK_ACCEPTED")


def resume_test() -> None:
    target = write_state({
        "eventType": "HOST_TEST",
        "status": "PASS",
        "nextExactAction": "continue current atomic step",
        "secret": "must_not_be_serialized",
    })
    payload = json.loads(target.read_text())
    require(target.stat().st_size <= MAX_CAPSULE_BYTES, "CAPSULE_TOO_LARGE")
    require(payload["accountIndependent"] is True, "ACCOUNT_SCOPE")
    require(payload["startupPolicy"]["skills"] == "LAZY_TRIGGER_ONLY", "SKILL_POLICY")
    require("secret" not in payload["lastEvent"], "EVENT_ALLOWLIST")
    require(payload["dirty"]["count"] > 0, "DIRTY_TRUTH_EMPTY")


def registry_test() -> None:
    result = subprocess.run(
        ["python3", "tools/agent_hub_tools/registry_runtime.py", "list"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    require(result.returncode == 0, "REGISTRY_EXIT")
    payload = json.loads(result.stdout)
    require(payload["errors"] == [], "REGISTRY_ERRORS")
    ids = {item["id"] for item in payload["tools"]}
    require("artifact-retention" in ids, "RETENTION_NOT_REGISTERED")
    require("live-resume-state" in ids, "RESUME_NOT_REGISTERED")


def main() -> int:
    retention_test()
    resume_test()
    registry_test()
    print(json.dumps({
        "status": "PASS",
        "retention": "REGISTERED_ONLY",
        "unknownPreserved": True,
        "currentPreserved": True,
        "liveResume": "ACCOUNT_INDEPENDENT_BOUNDED",
        "skills": "LAZY_TRIGGER_ONLY",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
