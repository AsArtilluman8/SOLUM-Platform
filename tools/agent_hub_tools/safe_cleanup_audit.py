#!/usr/bin/env python3
import json
import pathlib
import sys

from artifact_retention import retention_plan

json.loads(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--json" else {}
root = pathlib.Path.cwd().resolve()
allowed = [
    root / "apps" / "engine" / "build",
    root / "apps" / "solum-companion" / "build",
    root / "build",
    root / ".gradle",
]
rows = []
for path in allowed:
    size = sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) if path.exists() else 0
    rows.append({
        "path": str(path),
        "bytes": size,
        "status": "REPRODUCIBLE_CANDIDATE" if size else "ABSENT",
        "actionTaken": "NONE",
    })
try:
    registered = retention_plan(
        root / "_work" / "research_cache",
        "field_closed_loop",
        keep_last=2,
        max_bytes=1024 ** 3,
    )
except Exception as error:
    registered = {
        "status": "FAIL_CLOSED",
        "owner": "SolumArtifactRetention",
        "reasonCode": type(error).__name__,
        "actionTaken": "NONE",
    }
print(json.dumps({
    "title": "Аудит временных файлов",
    "mode": "READ_ONLY",
    "candidates": rows,
    "registeredRetention": registered,
    "note": "Ничего не удалено. Unknown/user/source files исключены.",
}, ensure_ascii=False))
