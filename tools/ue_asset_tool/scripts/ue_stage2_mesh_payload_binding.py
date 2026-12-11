#!/usr/bin/env python3
"""Join verified mesh payloads to authored consumers without claiming render parity."""
import argparse
import hashlib
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ueassettool.mesh import validate_glb
from ue_stage2_status_ready import write_atomic


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_payload(receipt, receipt_path):
    if receipt.get("schema") != "ueassettool.mesh-export/v1" or receipt.get("status") != "VERIFIED":
        raise ValueError("MESH_PAYLOAD_RECEIPT_NOT_VERIFIED")
    source = receipt["source"]
    if source.get("class") != "StaticMesh" or source.get("status") != "VERIFIED":
        raise ValueError("MESH_PAYLOAD_SOURCE_TYPE_CHANGED")
    if sha(Path(source["path"])) != source["sha256"]:
        raise ValueError("MESH_PAYLOAD_SOURCE_BYTES_CHANGED")
    output = Path(receipt["output"])
    # Older consumers repointed output to their packed SVXM transport. The
    # geometry receipt still identifies the original GLB by exact SHA256.
    if output.suffix != ".glb":
        output = receipt_path.with_name(receipt_path.name.removesuffix(".mesh.json") + ".glb")
    validation = validate_glb(output)
    if validation["sha256"] != receipt["geometry"]["glb_sha256"]:
        raise ValueError("MESH_PAYLOAD_OUTPUT_BYTES_CHANGED")
    if json.loads(json.dumps(validation)) != receipt.get("glb_validation"):
        raise ValueError("MESH_PAYLOAD_VALIDATION_CHANGED")
    if receipt["geometry"]["triangle_count"] * 3 != validation["validated_index_count"]:
        raise ValueError("MESH_PAYLOAD_INDEX_COUNT_CHANGED")
    return {"receipt": str(receipt_path), "receipt_sha256": sha(receipt_path),
            "source_sha256": source["sha256"], "source_engine": source["engine"],
            "source_object_name": source["object_name"], "glb": str(output),
            "glb_sha256": validation["sha256"], "geometry": receipt["geometry"],
            "status": "SOURCE_MESH_DESCRIPTION_PAYLOAD_VERIFIED",
            "cooked_render_data": "NOT_CERTIFIED", "renderer_execution": "NOT_TESTED"}


def load_provenance(data, catalog_path, input_manifest_path, export_index_path, export_cache, receipt_paths):
    """Bind payloads by exact imported package identity, never a basename search."""
    catalog = json.loads(catalog_path.read_bytes())
    manifest = json.loads(input_manifest_path.read_bytes())
    index = json.loads(export_index_path.read_bytes())
    cache = json.loads((export_cache / "manifest.json").read_bytes())
    if (sha(catalog_path) != manifest["catalog_sha256"]
            or index["input_archive_sha256"] != manifest["archive_sha256"]
            or cache["source_sha256"] != data["stage2_active_dependency_worklist"]["source_archive_sha256"]):
        raise ValueError("MESH_PAYLOAD_PACKAGE_PROVENANCE_CHANGED")
    result = {}
    for receipt_path in receipt_paths:
        receipt = json.loads(receipt_path.read_bytes())
        source = receipt["source"]
        rows = [row for row in catalog["packages"] if row.get("source_path") == source["path"]]
        if len(rows) != 1:
            raise ValueError("MESH_PAYLOAD_SOURCE_PACKAGE_AMBIGUOUS")
        row = rows[0]
        package = row["package_name"]
        roots = [root for root in row["roots"] if root["class"] == "StaticMesh"]
        if (row["state"] != "PACKAGE_CLASS_VERIFIED" or len(roots) != 1
                or row["source_sha256"] != source["sha256"] or row["engine"] != source["engine"]
                or not package.startswith("/Game/")):
            raise ValueError("MESH_PAYLOAD_SOURCE_PACKAGE_TYPE_OR_VERSION_CHANGED")
        imported = [entry for entry in manifest["files"]
                    if entry["path"] == package.removeprefix("/Game/") + ".uasset"]
        if (len(imported) != 1 or imported[0]["sha256"] != source["sha256"]
                or imported[0]["saved_engine"] != source["engine"]):
            raise ValueError("MESH_PAYLOAD_IMPORTED_PACKAGE_CHANGED")
        exported = index["packages"][package]
        if exported["status"] != "EXPORTED":
            raise ValueError("MESH_PAYLOAD_PACKAGE_NOT_EXPORTED")
        relative = Path(exported["file"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("MESH_PAYLOAD_UNSAFE_CACHE_PATH")
        raw = (export_cache / relative).read_bytes()
        if len(raw) != cache["files"][str(relative)]["compact_bytes"]:
            raise ValueError("MESH_PAYLOAD_CACHE_SIZE_CHANGED")
        typed = json.loads(gzip.decompress(raw))
        object_path = roots[0]["object"]
        objects = [obj for obj in typed["objects"] if obj["path"] == object_path]
        if (typed["package"] != package or len(objects) != 1
                or objects[0]["class"] != "/Script/Engine.StaticMesh"
                or object_path.rsplit(".", 1)[-1] != source["object_name"]):
            raise ValueError("MESH_PAYLOAD_TYPED_OBJECT_IDENTITY_CHANGED")
        result[str(receipt_path)] = {"object_path": object_path, "package": package,
            "package_export_file": str(relative), "package_export_sha256": cache["files"][str(relative)]["source_sha256"],
            "compact_payload_sha256": hashlib.sha256(raw).hexdigest(),
            "catalog_sha256": sha(catalog_path), "input_manifest_sha256": sha(input_manifest_path),
            "export_index_sha256": sha(export_index_path)}
    return result


def build_report(data, receipt_paths, provenance=None):
    if provenance is None:
        raise ValueError("MESH_PAYLOAD_PACKAGE_PROVENANCE_REQUIRED")
    resources = {}
    items = data["stage2_active_dependency_worklist"]["items"]
    for path in receipt_paths:
        receipt = json.loads(path.read_bytes())
        verified = verify_payload(receipt, path)
        identity = provenance[str(path)]
        key = "RENDERER_RESOURCE::" + identity["object_path"]
        if key not in items or items[key]["kind"] != "RENDERER_RESOURCE":
            raise ValueError("MESH_PAYLOAD_RESOURCE_IDENTITY_UNKNOWN:" + identity["object_path"])
        row = items[key]
        verified["package_provenance"] = identity
        if verified["source_engine"] not in row["source_versions"]:
            raise ValueError("MESH_PAYLOAD_SOURCE_VERSION_NOT_SELECTED")
        if key in resources:
            raise ValueError("MESH_PAYLOAD_DUPLICATE_RECEIPT")
        consumers = []
        for effect in data["effects"]:
            if effect["asset_path"] not in row["effect_refs"]:
                continue
            enabled = {m["instance"] for m in effect["emitters"] if m["enabled"]}
            for renderer in effect["renderer_resource_requirements"]:
                if renderer["emitter"] in enabled and row["key"] in renderer["resources"]:
                    consumers.append({"effect": effect["asset_path"],
                                      "emitter": renderer["emitter"],
                                      "renderer": renderer["renderer"]})
        if not consumers:
            raise ValueError("MESH_PAYLOAD_NO_ENABLED_AUTHORED_CONSUMER")
        verified["authored_consumers"] = consumers
        verified["remaining"] = ["Exact renderer mesh-slot and UserParamBinding selection",
                                 "Cooked RenderData/LOD/build settings versus source MeshDescription",
                                 "Material slots and actual material execution",
                                 "Source-derived instance transform/particle state"]
        resources[key] = verified
    return {"schema": "SOLUM_STAGE2_MESH_PAYLOAD_BINDING_V1", "resources": resources,
            "count": len(resources), "proof_credit": 0,
            "limits": "Authored resource/payload acquisition only; does not promote source behavior or visual parity"}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--receipts-dir", type=Path, required=True)
    for name in ("catalog", "input-manifest", "export-index", "export-cache"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    receipts = sorted(args.receipts_dir.glob("*.mesh.json"))
    provenance = load_provenance(data, args.catalog, args.input_manifest, args.export_index,
                                 args.export_cache, receipts)
    report = build_report(data, receipts, provenance)
    if args.write:
        data["stage2_mesh_payload_binding_v1"] = report
        write_atomic(args.requirements, original, data)
    print(json.dumps({"count": report["count"], "proof_credit": 0, "written": args.write}))


if __name__ == "__main__":
    main()
