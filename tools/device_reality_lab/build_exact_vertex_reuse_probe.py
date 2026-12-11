#!/usr/bin/env python3
"""PROBE: exact full-attribute index aliasing; no topology/pose/quality reduction.

Only explicit normal+tangent glTF primitives without morphs/extensions are eligible.
No asset names participate. Original attribute buffers stay byte-identical: replace only
indices with equivalent existing vertex indices, preserving triangle and corner order.
Generic shader vertex-ID-dependent custom materials are not certified by this glTF probe.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from build_prepared_pose_surface_probe import Glb, sha, DTYPES, WIDTHS


def raw_accessor(b, index):
    a = b.g["accessors"][index]
    if "sparse" in a or "bufferView" not in a:
        raise ValueError("SPARSE_OR_IMPLICIT_ACCESSOR_UNSUPPORTED")
    v = b.g["bufferViews"][a["bufferView"]]
    if v.get("extensions") or v.get("buffer", 0) != 0:
        raise ValueError("EXTERNAL_OR_COMPRESSED_VIEW_UNSUPPORTED")
    dt = np.dtype(DTYPES[a["componentType"]])
    width = WIDTHS[a["type"]]
    return np.ndarray((a["count"], width), dtype=dt, buffer=b.data,
        offset=v.get("byteOffset", 0)+a.get("byteOffset", 0),
        strides=(v.get("byteStride", width*dt.itemsize), dt.itemsize)).copy()


def keys(b, attributes):
    # Compare raw full-attribute bytes, including UV, normal, tangent and ALL skin weights.
    columns = [np.ascontiguousarray(raw_accessor(b, i)).view(np.uint8)
               .reshape(b.g["accessors"][i]["count"], -1)
               for _, i in sorted(attributes.items())]
    packed = np.ascontiguousarray(np.concatenate(columns, axis=1))
    return packed.view(np.dtype((np.void, packed.shape[1]))).ravel()


def append_indices(b, index_values):
    values = np.asarray(index_values, dtype="<u4")
    b.data.extend(b"\0" * (-len(b.data) % 4))
    view = len(b.g["bufferViews"])
    b.g["bufferViews"].append(dict(buffer=0, byteOffset=len(b.data),
        byteLength=values.nbytes, target=34963))
    b.data.extend(values.tobytes())
    accessor = len(b.g["accessors"])
    b.g["accessors"].append(dict(bufferView=view, componentType=5125,
        count=len(values), type="SCALAR", min=[int(values.min())], max=[int(values.max())]))
    return accessor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--parity-manifest", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    started = time.monotonic()
    b = Glb(args.source)
    before = copy.deepcopy(b.g)
    old_bytes = len(b.data)
    original_binary_hash = hashlib.sha256(b.data).hexdigest()
    report = dict(schema="solum.exact_vertex_index_reuse/v1", oracleOnly=True,
        sourceSha256=sha(args.source), selection="RAW_FULL_ATTRIBUTE_EQUALITY_AND_EXPLICIT_TANGENT_NO_MORPH",
        poseChanged=False, trianglesRemoved=0, materialsChanged=False, texturesChanged=False,
        triangleOrderChanged=False, attributeBuffersRebuilt=False, assetNamesUsed=False,
        unsupportedRemainSource=True, runtimePerformance="NOT_MEASURED", primitives=[])
    cache = {}
    for mi, mesh in enumerate(b.g["meshes"]):
        for pi, primitive in enumerate(mesh["primitives"]):
            attr = primitive["attributes"]
            row = dict(mesh=mi, primitive=pi, status="SOURCE")
            report["primitives"].append(row)
            if primitive.get("mode", 4) != 4 or primitive.get("targets") or primitive.get("extensions"):
                row["reason"] = "UNSUPPORTED_TOPOLOGY_MORPH_OR_EXTENSION"; continue
            if "NORMAL" not in attr or "TANGENT" not in attr or "indices" not in primitive:
                # Re-indexing auto-generated tangent frames can change corner smoothing.
                row["reason"] = "MISSING_EXPLICIT_TANGENT_OR_INDEX_CONTRACT"; continue
            key = tuple(sorted(attr.items()))
            try:
                if key not in cache:
                    records = keys(b, attr)
                    _, first, inverse = np.unique(records, return_index=True, return_inverse=True)
                    alias = first[inverse].astype(np.uint32)
                    assert np.array_equal(records, records[alias])
                    cache[key] = records, alias
                records, alias = cache[key]
                original = raw_accessor(b, primitive["indices"]).ravel().astype(np.uint32)
            except ValueError as e:
                row["reason"] = str(e); continue
            rewritten = alias[original]
            assert len(original) == len(rewritten) and len(original) % 3 == 0
            assert np.array_equal(records[original], records[rewritten])
            # Host cache opportunity, NOT native shader-invocation or FPS evidence.
            row.update(indexCount=len(original), triangles=len(original)//3,
                sourceReferencedVertices=len(np.unique(original)),
                candidateReferencedVertices=len(np.unique(rewritten)),
                changedIndexSlots=int(np.count_nonzero(original != rewritten)),
                triangleCornerAttributeEquality=True)
            if np.array_equal(original, rewritten):
                row["reason"] = "NO_DUPLICATES"; continue
            primitive["indices"] = append_indices(b, rewritten)
            row.update(status="EXACT_INDEX_ALIAS", reason="FULL_CORNER_ATTRIBUTES_IDENTICAL")
    for field in ("materials", "textures", "images", "nodes", "animations", "skins", "scenes"):
        assert b.g.get(field) == before.get(field), field
    for old, new in zip(before["meshes"], b.g["meshes"]):
        for a, c in zip(old["primitives"], new["primitives"]):
            assert {k:v for k,v in a.items() if k != "indices"} == {k:v for k,v in c.items() if k != "indices"}
    assert hashlib.sha256(b.data[:old_bytes]).hexdigest() == original_binary_hash
    args.output.mkdir(parents=True, exist_ok=True)
    artifact = args.output / "exact_vertex_index_reuse.glb"
    b.save(artifact)
    report.update(candidateSha256=sha(artifact), candidateBytes=artifact.stat().st_size,
        addedIndexBytes=len(b.data)-old_bytes, offlineSeconds=time.monotonic()-started,
        originalBufferBytesUnchanged=True,
        eligiblePrimitiveCount=sum(r["status"] == "EXACT_INDEX_ALIAS" for r in report["primitives"]))
    (args.output/"offline_receipt.json").write_text(json.dumps(report, indent=2)+"\n")
    base = json.loads(args.parity_manifest.read_text())
    base.update(candidateId="EXACT_FULL_ATTRIBUTE_VERTEX_INDEX_REUSE_V1",
        declaredVariable="INDEX_ALIAS_ONLY_ALL_TRIANGLE_CORNER_ATTRIBUTES_IDENTICAL",
        experimentConfig={"exactVertexIndexReuseAsset": True, "sourceStageSha256": report["sourceSha256"]},
        assets=[dict(source=str(artifact.resolve()), target="private_premium/meadow/meadow_quinn_stage.glb",
                     sha256=report["candidateSha256"])], javaClassGlobs=[])
    (args.output/"manifest.json").write_text(json.dumps(base, indent=2)+"\n")
    base.update(candidateId="SOURCE", declaredVariable="NONE_SOURCE_NATIVE_JAVA_PARITY",
                assets=[], experimentConfig={})
    (args.output/"source_manifest.json").write_text(json.dumps(base, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
