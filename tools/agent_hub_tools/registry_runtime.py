#!/usr/bin/env python3
"""Trusted hot-load registry for Solum Agent Hub.

The APK only calls this fixed runner. Tool definitions and scripts may be updated in the
trusted repository without rebuilding Android UI.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import subprocess
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "tools" / "agent_hub_registry"
TOOL_ROOT = (ROOT / "tools" / "agent_hub_tools").resolve()
ALLOWED_ICONS = {"search", "diagnostics", "cleanup", "test", "research", "build", "git", "tool"}
ALLOWED_SAFETY = {"READ_ONLY", "WRITE_SCOPED", "DESTRUCTIVE_CONFIRM"}
ALLOWED_KEYS = {
    "id", "title", "description", "entrypoint", "argumentsSchema", "resultSchema",
    "safetyLevel", "timeoutSeconds", "iconKey", "confirmationRequired",
}


def validate(item: dict[str, Any], source: pathlib.Path) -> dict[str, Any]:
    unknown = set(item) - ALLOWED_KEYS
    if unknown:
        raise ValueError("unknown_keys:" + ",".join(sorted(unknown)))
    tool_id = item.get("id", "")
    if not isinstance(tool_id, str) or not tool_id.replace("-", "").isalnum() or not tool_id[0].isalpha():
        raise ValueError("invalid_id")
    if len(tool_id) < 3 or len(tool_id) > 48:
        raise ValueError("invalid_id_length")
    for key, limit in (("title", 80), ("description", 400)):
        if not isinstance(item.get(key), str) or not item[key].strip() or len(item[key]) > limit:
            raise ValueError("invalid_" + key)
    relative = pathlib.PurePosixPath(str(item.get("entrypoint", "")))
    if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("tools", "agent_hub_tools"):
        raise ValueError("entrypoint_not_trusted")
    target = (ROOT / relative).resolve()
    if TOOL_ROOT not in target.parents or not target.is_file():
        raise ValueError("entrypoint_missing")
    safety = item.get("safetyLevel")
    if safety not in ALLOWED_SAFETY:
        raise ValueError("invalid_safety")
    if item.get("iconKey", "tool") not in ALLOWED_ICONS:
        raise ValueError("invalid_icon")
    timeout = int(item.get("timeoutSeconds", 120))
    if not 5 <= timeout <= 3600:
        raise ValueError("invalid_timeout")
    if not isinstance(item.get("argumentsSchema", {}), dict) or not isinstance(item.get("resultSchema", {}), dict):
        raise ValueError("invalid_schema")
    normalized = dict(item)
    normalized["timeoutSeconds"] = timeout
    normalized["iconKey"] = item.get("iconKey", "tool")
    normalized["confirmationRequired"] = bool(item.get("confirmationRequired", safety != "READ_ONLY"))
    normalized["_source"] = str(source.relative_to(ROOT))
    normalized["_target"] = str(target)
    return normalized


def load_registry() -> tuple[list[dict[str, Any]], list[str]]:
    tools: list[dict[str, Any]] = []
    errors: list[str] = []
    seen: set[str] = set()
    for source in sorted(REGISTRY.glob("*.json")):
        try:
            item = validate(json.loads(source.read_text()), source)
            if item["id"] in seen:
                raise ValueError("duplicate_id")
            seen.add(item["id"])
            tools.append(item)
        except Exception as error:
            errors.append(source.name + ":" + str(error)[:200])
    return tools, errors


def public(item: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in item.items() if not key.startswith("_")}


def list_tools() -> int:
    tools, errors = load_registry()
    print(json.dumps({
        "schema": "solum.agent_hub.tool_registry",
        "schemaVersion": 1,
        "checkedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "tools": [public(item) for item in tools],
        "errors": errors,
    }, ensure_ascii=False, indent=2))
    return 0


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> None:
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    if not isinstance(properties, dict) or not isinstance(required, set):
        raise ValueError("arguments_schema_invalid")
    if required - set(arguments):
        raise ValueError("arguments_missing:" + ",".join(sorted(required - set(arguments))))
    if set(arguments) - set(properties):
        raise ValueError("arguments_unknown:" + ",".join(sorted(set(arguments) - set(properties))))
    for name, value in arguments.items():
        expected = properties[name].get("type")
        valid = (
            (expected == "string" and isinstance(value, str))
            or (expected == "boolean" and isinstance(value, bool))
            or (expected == "integer" and isinstance(value, int) and not isinstance(value, bool))
        )
        if not valid:
            raise ValueError("argument_type:" + name)


def run_tool(tool_id: str, raw_arguments: str) -> int:
    tools, errors = load_registry()
    matches = [item for item in tools if item["id"] == tool_id]
    if not matches:
        print(json.dumps({"status": "ERROR", "reasonCode": "TOOL_NOT_FOUND", "registryErrors": errors}, ensure_ascii=False))
        return 40
    item = matches[0]
    try:
        arguments = json.loads(raw_arguments)
        if not isinstance(arguments, dict):
            raise ValueError("arguments_not_object")
        validate_arguments(item.get("argumentsSchema", {}), arguments)
        if item["safetyLevel"] == "DESTRUCTIVE_CONFIRM" and arguments.get("confirmed") is not True:
            raise ValueError("explicit_confirmation_required")
    except Exception as error:
        print(json.dumps({"status": "ERROR", "reasonCode": "ARGUMENTS_INVALID", "detail": str(error)}, ensure_ascii=False))
        return 41

    target = pathlib.Path(item["_target"])
    command = [sys.executable, str(target), "--json", json.dumps(arguments, ensure_ascii=False)]
    try:
        result = subprocess.run(
            command, cwd=ROOT, text=True, capture_output=True,
            timeout=item["timeoutSeconds"], check=False,
        )
    except subprocess.TimeoutExpired:
        print(json.dumps({"status": "ERROR", "reasonCode": "TOOL_TIMEOUT", "toolId": tool_id}, ensure_ascii=False))
        return 42
    if result.returncode != 0:
        print(json.dumps({
            "status": "ERROR", "reasonCode": "TOOL_PROCESS_FAILED", "toolId": tool_id,
            "exitCode": result.returncode, "detail": result.stderr[-1000:],
        }, ensure_ascii=False))
        return 43
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(json.dumps({"status": "ERROR", "reasonCode": "TOOL_RESULT_INVALID", "toolId": tool_id}, ensure_ascii=False))
        return 44
    print(json.dumps({
        "schema": "solum.agent_hub.tool_result", "schemaVersion": 1,
        "toolId": tool_id, "status": "OK", "result": payload,
        "finishedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        return 2
    if sys.argv[1] == "list" and len(sys.argv) == 2:
        return list_tools()
    if sys.argv[1] == "run" and len(sys.argv) == 4:
        return run_tool(sys.argv[2], sys.argv[3])
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

