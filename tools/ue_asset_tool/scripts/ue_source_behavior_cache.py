#!/usr/bin/env python3
"""Small, hash-bound diagnostic cache of the existing Editor export / exact UE source.

No translator, runtime, Editor job or simulation is executed. Compact graphs retain
all node properties except presentation metadata and retain every pin connection.
"""
import argparse
import base64
import hashlib
import gzip
import json
import re
from pathlib import Path
import subprocess
import tarfile

UE_COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
EDITOR_ONLY_NODE_FIELDS = {
    "NodePosX", "NodePosY", "NodeWidth", "NodeHeight", "NodeComment", "ErrorMsg",
    "ErrorType", "bHasCompilerMessage", "bCommentBubblePinned", "bCommentBubbleVisible",
    "bCanResizeNode", "bCanRenameNode", "AdvancedPinDisplay", "DeprecatedPins",
}


def props(obj):
    return {p["name"]: p.get("value_ue_text") for p in obj.get("properties", [])}


def compact_graph(doc):
    result = {k: v for k, v in doc.items() if k != "nodes"}
    result["nodes"] = []
    for node in doc.get("nodes", []):
        value = {k: v for k, v in node.items() if k not in ("native_properties", "pins")}
        value["properties"] = {k: v for k, v in props(node.get("native_properties", {})).items()
                               if k not in EDITOR_ONLY_NODE_FIELDS}
        value["pins"] = []
        for pin in node.get("pins", []):
            p = {k: v for k, v in pin.items() if k not in ("type", "linked_owner_pin_guids")}
            p["type"] = props(pin.get("type", {}))
            value["pins"].append(p)
        result["nodes"].append(value)
    return result


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def read_cached(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)


def export_cache(directory, cache):
    index = json.loads((directory / "index.json").read_text())
    receipt = json.loads((directory / "execution_receipt.json").read_text())
    archive = directory / "ue_editor_all50_export.tar.gz"
    expected = receipt["output_files"][archive.name]
    with archive.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != expected["sha256"]:
        raise ValueError("SOURCE_ARCHIVE_SHA256_MISMATCH")
    marker = cache / "manifest.json"
    if marker.exists():
        old = json.loads(marker.read_text())
        if old.get("source_sha256") != actual or old.get("schema") != 2:
            raise ValueError("CACHE_IDENTITY_MISMATCH_USE_SEPARATE_VERSION")
        if all((cache / p).is_file() for p in old["files"]):
            print(json.dumps({"cache": str(cache), "status": "REUSED", "files": len(old["files"])}))
            return
    wanted = {v["file"] for v in index["graphs"].values() if v.get("file")}
    wanted.update(r["file"] for r in index["roots"])
    wanted.update(v["file"] for v in index["packages"].values() if v.get("file"))
    manifest = {"schema": 2, "source_sha256": actual, "encoding": "gzip-json (member paths preserved)", "files": {}}
    total = 0
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if name not in wanted or not member.isfile():
                continue
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("UNSAFE_MEMBER_PATH")
            raw = stream.extractfile(member).read()
            doc = json.loads(raw)
            if name.startswith("graphs/"):
                doc = compact_graph(doc)
            elif name.startswith("packages/"):
                # Node graphs have their own exact versioned records. Keep material,
                # enum, DI and other resource objects; skip duplicated editor graphs.
                doc["objects"] = [o for o in doc.get("objects", []) if not (
                    o.get("class", "").startswith("/Script/NiagaraEditor.NiagaraNode") or
                    o.get("class", "") in ("/Script/NiagaraEditor.NiagaraGraph",
                        "/Script/Engine.EdGraphNode_Comment", "/Script/Niagara.NiagaraScript"))]
            dest = cache / name
            compressed = gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(), compresslevel=3, mtime=0)
            total += len(compressed)
            if total > 150 * 1024 * 1024:
                raise ValueError("COMPACT_CACHE_EXCEEDS_150_MIB_BOUND")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(compressed)
            manifest["files"][name] = {"source_sha256": hashlib.sha256(raw).hexdigest(),
                                       "compact_bytes": dest.stat().st_size}
    if set(manifest["files"]) != wanted:
        raise ValueError("CACHE_MEMBERS_MISSING")
    write_json(marker, manifest)
    print(json.dumps({"cache": str(cache), "files": len(wanted), "bytes": total, "status": "CREATED"}))


def source_cache(cache, paths, commit=UE_COMMIT):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("SOURCE_COMMIT_NOT_FULL_SHA")
    failed = []
    for path in paths:
        if not path.startswith("Engine/") or ".." in Path(path).parts:
            raise ValueError("SOURCE_PATH_OUTSIDE_ENGINE")
        destination = cache / commit / path
        metadata = subprocess.run(["gh", "api",
            f"repos/EpicGames/UnrealEngine/contents/{path}?ref={commit}"],
            capture_output=True, timeout=60, check=False)
        if metadata.returncode:
            failed.append(path)
            print(json.dumps({"OWNER": "UE_SOURCE_ACQUISITION", "REASON_CODE": "SOURCE_METADATA_UNAVAILABLE",
                "INPUT_STATE": path, "EXPECTED": commit + ":Git blob identity",
                "ACTUAL": "GH_EXIT_" + str(metadata.returncode),
                "ACTION_TAKEN": "CONTINUE_INDEPENDENT_FILES"}), flush=True)
            continue
        identity = json.loads(metadata.stdout)
        if identity.get("type") != "file" or not re.fullmatch(r"[0-9a-f]{40}", identity.get("sha", "")):
            raise ValueError("SOURCE_METADATA_NOT_FILE")
        if destination.exists():
            raw = destination.read_bytes()
        elif identity.get('encoding') == 'base64' and identity.get('content'):
            # The same authenticated Git metadata response already carries the
            # small blob. Keep the existing size/Git-blob verification below;
            # avoid a redundant raw request and its independent network failure.
            encoded = identity['content']
            if not isinstance(encoded, str) or len(encoded) > 8 * 1024 * 1024:
                raise ValueError('SOURCE_METADATA_CONTENT_SIZE_UNEXPECTED')
            raw = base64.b64decode(''.join(encoded.split()), validate=True)
            if not raw or len(raw) > 4 * 1024 * 1024:
                raise ValueError('SOURCE_SIZE_UNEXPECTED')
        else:
            result = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw+json",
                f"repos/EpicGames/UnrealEngine/contents/{path}?ref={commit}"],
                capture_output=True, timeout=60, check=False)
            if result.returncode:
                http = re.search(rb"HTTP (\d{3})", result.stderr + result.stdout)
                reason = "HTTP_" + http[1].decode() if http else "GH_READ_EXIT_" + str(result.returncode)
                print(json.dumps({"OWNER": "UE_SOURCE_ACQUISITION", "REASON_CODE": reason,
                                  "INPUT_STATE": path, "EXPECTED": commit + ":file",
                                  "ACTUAL": "NO_SOURCE_BODY", "ACTION_TAKEN": "CONTINUE_INDEPENDENT_FILES"}), flush=True)
                failed.append(path)
                continue
            raw = result.stdout
            if len(raw) > 4 * 1024 * 1024 or not raw:
                raise ValueError("SOURCE_SIZE_UNEXPECTED")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != identity["sha"] or len(raw) != identity.get("size"):
            failed.append(path)
            print(json.dumps({"OWNER": "UE_SOURCE_ACQUISITION", "REASON_CODE": "SOURCE_BLOB_MISMATCH",
                "INPUT_STATE": path, "EXPECTED": identity["sha"], "ACTUAL": blob,
                "ACTION_TAKEN": "KEEP_EXISTING_CACHE_UNCHANGED_CONTINUE"}), flush=True)
            continue
        if not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
        print(json.dumps({"path": str(destination), "bytes": len(raw),
                          "sha256": hashlib.sha256(raw).hexdigest(), "git_blob": blob,
                          "commit": commit, "identity": "VERIFIED"}))
    if failed:
        raise RuntimeError("SOURCE_BATCH_MISSING_FILES:" + str(len(failed)))


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--export-dir", type=Path)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--source", action="append", default=[])
    parser.add_argument("--source-commit", default=UE_COMMIT)
    args = parser.parse_args()
    if args.export_dir:
        export_cache(args.export_dir, args.cache)
    if args.source:
        source_cache(args.cache, args.source, args.source_commit)


if __name__ == "__main__":
    main()
