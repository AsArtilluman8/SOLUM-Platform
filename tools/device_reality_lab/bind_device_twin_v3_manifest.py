#!/usr/bin/env python3
"""Bind a reusable Device Twin manifest to one exact immutable APK identity."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import zipfile


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True)
    parser.add_argument("--template", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    apk = pathlib.Path(args.apk).resolve()
    template = pathlib.Path(args.template).resolve()
    output = pathlib.Path(args.output).resolve()
    value = json.loads(template.read_text(encoding="utf-8"))
    if value.get("schema") != "solum.device_twin.hot_overlay/v1":
        raise ValueError("device_twin_manifest_schema_invalid")
    with zipfile.ZipFile(apk, "r") as archive:
        identity = json.loads(archive.read("assets/solum_build_identity.json"))
    value["baseApkSha256"] = sha256(apk)
    value["baseBuildId"] = str(identity.get("buildId", "UNKNOWN"))
    if value["baseBuildId"] == "UNKNOWN":
        raise ValueError("device_twin_apk_build_id_unknown")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    print(f"BOUND_MANIFEST={output}")
    print(f"BASE_APK_SHA256={value['baseApkSha256']}")
    print(f"BASE_BUILD_ID={value['baseBuildId']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
