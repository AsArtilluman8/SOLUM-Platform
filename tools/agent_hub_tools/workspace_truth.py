#!/usr/bin/env python3
import json
import pathlib
import subprocess
import sys
from collections import Counter

arguments = json.loads(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--json" else {}
root = pathlib.Path.cwd().resolve()
status = subprocess.run(["git", "-C", str(root), "status", "--short"], text=True, capture_output=True)
branch = subprocess.run(["git", "-C", str(root), "branch", "--show-current"], text=True, capture_output=True)
head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], text=True, capture_output=True)
files = [line[3:] for line in status.stdout.splitlines() if len(line) >= 4]
groups = Counter(path.split("/", 1)[0] for path in files)
runtime = subprocess.run(
    ["bash", ".codex/harness_v2/tools/runtime_paths.sh"],
    cwd=root, text=True, capture_output=True,
)
runtime_values = dict(
    line.split("=", 1) for line in runtime.stdout.splitlines() if "=" in line
)
mission_path = pathlib.Path(runtime_values.get("CURRENT_MISSION", "/missing"))
resume_path = mission_path.parent / "LIVE_RESUME_STATE.json"
resume = {"exists": resume_path.is_file(), "path": str(resume_path)}
if resume_path.is_file():
    try:
        payload = json.loads(resume_path.read_text())
        resume.update({
            "bytes": resume_path.stat().st_size,
            "updatedAt": payload.get("updatedAt", "UNKNOWN"),
            "accountIndependent": payload.get("accountIndependent") is True,
            "mission": payload.get("mission", {}).get("name", "UNKNOWN"),
            "lastEvent": payload.get("lastEvent", {}),
        })
    except (OSError, json.JSONDecodeError):
        resume["status"] = "INVALID"
print(json.dumps({
    "title": "Git/workspace truth",
    "branch": branch.stdout.strip() or "UNKNOWN",
    "head": head.stdout.strip() or "UNKNOWN",
    "dirtyCount": len(files),
    "files": files[:60],
    "bounded": len(files) > 60,
    "topLevelGroups": dict(sorted(groups.items())),
    "liveResume": resume,
}, ensure_ascii=False))
