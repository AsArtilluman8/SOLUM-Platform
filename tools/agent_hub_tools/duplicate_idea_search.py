#!/usr/bin/env python3
import json
import pathlib
import subprocess
import sys

arguments = json.loads(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--json" else {}
query = str(arguments.get("query", "")).strip()
if len(query) < 3 or len(query) > 160:
    raise SystemExit("query_length_invalid")
root = pathlib.Path.cwd().resolve()
targets = [path for path in (root / "SOLUM_KB", root / "_work" / "agent_reports") if path.exists()]
command = ["rg", "-l", "-i", "-F", "--glob", "*.md", "--glob", "*.txt", "--", query] + [str(path) for path in targets]
result = subprocess.run(command, text=True, capture_output=True, timeout=30)
matches = [str(pathlib.Path(line).resolve().relative_to(root)) for line in result.stdout.splitlines()[:30]]
print(json.dumps({
    "title": "Похожие идеи",
    "query": query,
    "matches": matches,
    "matchCountShown": len(matches),
    "action": "SKIP_CONTINUE_OR_REOPEN_WITH_REASON",
}, ensure_ascii=False))

