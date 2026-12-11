#!/usr/bin/env python3
"""STATIC/dt=0 oracle: bake current glTF pose into an isolated asset overlay.

Not a production animation cache. Unsupported attribute/deformation classes stay SOURCE.
Geometry topology, material packages, texture bytes and population are preserved.
The generic glTF tangent representation repacks weighted normals; numeric and physical
image error must be checked, not called mathematically exact merely because it loads.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import time

import numpy as np


DTYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    if np.any(n < 1e-12):
        raise ValueError("DEGENERATE_NORMAL_OR_TANGENT")
    return v / n


def local(node):
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    q = np.array([x, y, z, w], dtype=np.float64)
    x, y, z, w = q / np.linalg.norm(q)
    r = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                  [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                  [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(node.get("scale", [1, 1, 1]))[None, :]
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


class Glb:
    def __init__(self, path):
        with Path(path).open("rb") as f:
            magic, version, length = struct.unpack("<III", f.read(12))
            assert magic == 0x46546c67 and version == 2
            n, kind = struct.unpack("<II", f.read(8))
            assert kind == 0x4e4f534a
            self.g = json.loads(f.read(n))
            n, kind = struct.unpack("<II", f.read(8))
            assert kind == 0x004e4942
            self.data = bytearray(f.read(n))
            assert f.tell() == length

    def read(self, idx):
        a = self.g["accessors"][idx]
        if "sparse" in a or "bufferView" not in a:
            raise ValueError("UNSUPPORTED_SPARSE_OR_IMPLICIT_ACCESSOR")
        v = self.g["bufferViews"][a["bufferView"]]
        assert v.get("buffer", 0) == 0 and not v.get("extensions")
        dt = np.dtype(DTYPES[a["componentType"]])
        width = WIDTHS[a["type"]]
        out = np.ndarray((a["count"], width), dtype=dt, buffer=self.data,
                         offset=v.get("byteOffset", 0)+a.get("byteOffset", 0),
                         strides=(v.get("byteStride", width*dt.itemsize), dt.itemsize)).copy()
        if a.get("normalized"):
            assert a["componentType"] != 5126
            info = np.iinfo(dt)
            out = np.maximum(out.astype(np.float64) / info.max, -1.0)
        return out

    def append(self, values, kind):
        values = np.asarray(values, dtype="<f4")
        assert np.all(np.isfinite(values))
        self.data.extend(b"\0" * (-len(self.data) % 4))
        view = len(self.g["bufferViews"])
        self.g["bufferViews"].append({"buffer": 0, "byteOffset": len(self.data),
                                     "byteLength": values.nbytes, "target": 34962})
        self.data.extend(values.tobytes())
        access = len(self.g["accessors"])
        self.g["accessors"].append({"bufferView": view, "componentType": 5126,
                                   "count": len(values), "type": kind,
                                   "min": values.min(axis=0).tolist(),
                                   "max": values.max(axis=0).tolist()})
        return access

    def save(self, path):
        self.g["buffers"][0]["byteLength"] = len(self.data)
        j = json.dumps(self.g, separators=(",", ":"), ensure_ascii=True).encode()
        j += b" " * (-len(j) % 4)
        self.data.extend(b"\0" * (-len(self.data) % 4))
        with Path(path).open("xb") as f:
            f.write(struct.pack("<III", 0x46546c67, 2, 28+len(j)+len(self.data)))
            f.write(struct.pack("<II", len(j), 0x4e4f534a)); f.write(j)
            f.write(struct.pack("<II", len(self.data), 0x004e4942)); f.write(self.data)


def build(source, output):
    started = time.monotonic()
    b = Glb(source)
    original = copy.deepcopy(b.g)
    nodes = copy.deepcopy(b.g["nodes"])
    animation = b.g["animations"][0]
    for channel in animation["channels"]:
        sampler = animation["samplers"][channel["sampler"]]
        times = b.read(sampler["input"]).ravel()
        assert times[0] == 0 and sampler.get("interpolation", "LINEAR") == "LINEAR"
        path = channel["target"]["path"]
        assert path in ("rotation", "translation", "scale")
        nodes[channel["target"]["node"]][path] = b.read(sampler["output"])[0].tolist()
    parents = {}
    for i, n in enumerate(nodes):
        for child in n.get("children", []):
            assert child not in parents
            parents[child] = i
    world = {}

    def global_matrix(i):
        if i not in world:
            world[i] = (global_matrix(parents[i]) if i in parents else np.eye(4)) @ local(nodes[i])
        return world[i]

    # ResourceLoader normalizes each WEIGHTS_0 once per primitive, including shared accessors.
    normalization_repeats = {}
    for mesh in b.g["meshes"]:
        for prim in mesh["primitives"]:
            idx = prim["attributes"].get("WEIGHTS_0")
            if idx is not None:
                normalization_repeats[idx] = normalization_repeats.get(idx, 0)+1
    report = {"schema": "solum.prepared_current_pose.oracle/v1", "scope": "STATIC_ANIMATION_0_TIME_0_ONLY",
              "production": False, "sourceSha256": sha(source), "nodes": [],
              "currentViewFresh": True, "currentLightFresh": True, "finalRgbReuse": False,
              "exactNormals": False, "normalCaveat": "glTF quaternion repack normalizes/orthogonalizes weighted frame; physical quality required",
              "typedDependencies": ["GEOMETRY", "POSE", "RESOURCE"],
              "updateCost": "UNKNOWN_STATIC_ORACLE_EXCLUDES_DYNAMIC_PREPARATION_COST"}
    before_bytes = len(b.data)
    for ni, n in enumerate(b.g["nodes"]):
        if "skin" not in n:
            continue
        m = b.g["meshes"][n["mesh"]]
        item = {"node": ni, "mesh": n["mesh"], "skin": n["skin"], "status": "SOURCE"}
        report["nodes"].append(item)
        if any(p.get("targets") or "JOINTS_1" in p["attributes"] or
               "TANGENT" not in p["attributes"] for p in m["primitives"]):
            item["reason"] = "MORPH_OR_EXTENDED_WEIGHTS_OR_MISSING_TANGENT_NOT_CERTIFIED"
            continue
        if sum(x.get("mesh") == n["mesh"] for x in b.g["nodes"]) != 1:
            item["reason"] = "SHARED_MESH_DIFFERENT_SKIN_TARGET_UNSUPPORTED"
            continue
        skin = b.g["skins"][n["skin"]]
        ibm = b.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        inv = np.linalg.inv(global_matrix(ni))
        bones = np.array([(inv @ global_matrix(j)).astype(np.float32) @ ibm[k]
                          for k, j in enumerate(skin["joints"])], dtype=np.float32)
        cofs = np.array([np.linalg.det(x[:3, :3])*np.linalg.inv(x[:3, :3]).T for x in bones])
        cache = {}
        stats = []
        for p in m["primitives"]:
            attrs = p["attributes"]
            key = tuple(sorted(attrs.items()))
            if key not in cache:
                pos = b.read(attrs["POSITION"])
                norm = b.read(attrs["NORMAL"])
                tangent = b.read(attrs["TANGENT"])
                joints = b.read(attrs["JOINTS_0"]).astype(np.int32)
                weights = b.read(attrs["WEIGHTS_0"]).astype(np.float32)
                # ResourceLoader explicitly skips integer accessors. Their normalized
                # vertex fetch is authoritative; do not silently renormalize them here.
                weight_accessor = b.g["accessors"][attrs["WEIGHTS_0"]]
                repeats = normalization_repeats[attrs["WEIGHTS_0"]] if weight_accessor["componentType"] == 5126 else 0
                if not repeats:
                    assert weight_accessor.get("normalized")
                for _ in range(repeats):
                    sums = ((weights[:, 0]+weights[:, 1])+weights[:, 2])+weights[:, 3]
                    assert np.all(sums > 0)
                    weights /= sums[:, None]
                assert np.all(weights >= 0) and joints.max() < len(bones)
                new_pos = np.zeros_like(pos)
                new_norm = np.zeros_like(norm)
                new_tan = np.zeros_like(tangent[:, :3])
                for k in range(4):
                    mat = bones[joints[:, k]]
                    tpos = pos[:, 0, None]*mat[:, :3, 0] + (pos[:, 1, None]*mat[:, :3, 1] +
                           (pos[:, 2, None]*mat[:, :3, 2]+mat[:, :3, 3]))
                    new_pos += weights[:, k, None]*tpos
                    cof = cofs[joints[:, k]]
                    new_norm += weights[:, k, None]*unit(np.einsum("nij,nj->ni", cof, norm))
                    new_tan += weights[:, k, None]*unit(np.einsum("nij,nj->ni", cof, tangent[:, :3]))
                stats.append({"vertices": len(pos), "maxPositionDelta": float(np.max(np.linalg.norm(new_pos-pos, axis=1))),
                              "maxWeightedNormalLengthDeviation": float(np.max(np.abs(np.linalg.norm(new_norm, axis=1)-1))),
                              "maxWeightedTangentLengthDeviation": float(np.max(np.abs(np.linalg.norm(new_tan, axis=1)-1)))})
                baked = {k:v for k,v in attrs.items() if not k.startswith(("JOINTS_", "WEIGHTS_"))}
                baked["POSITION"] = b.append(new_pos, "VEC3")
                baked["NORMAL"] = b.append(unit(new_norm), "VEC3")
                tangent[:, :3] = unit(new_tan)
                baked["TANGENT"] = b.append(tangent, "VEC4")
                cache[key] = baked
            p["attributes"] = dict(cache[key])
        del n["skin"]
        item.update(status="PREPARED_CURRENT_POSE", reason="STATIC_FOUR_WEIGHT_EXPLICIT_TANGENT_CAPABILITY",
                    stats=stats, primitives=len(m["primitives"]),
                    triangles=sum(b.g["accessors"][p["indices"]]["count"]//3 for p in m["primitives"]))
    # Lossless immutable parts and topology checked before any physical test.
    for k in ("materials", "textures", "images", "animations", "skins", "scenes"):
        assert b.g.get(k) == original.get(k), k
    for old, new in zip(original["meshes"], b.g["meshes"]):
        for a, c in zip(old["primitives"], new["primitives"]):
            assert {k:v for k,v in a.items() if k != "attributes"} == {k:v for k,v in c.items() if k != "attributes"}
    output.mkdir(parents=True, exist_ok=True)
    artifact = output / "prepared_current_pose.glb"
    b.save(artifact)
    report.update(outputSha256=sha(artifact), extraAttributeBytes=len(b.data)-before_bytes,
                  bakedNodes=sum(n["status"] == "PREPARED_CURRENT_POSE" for n in report["nodes"]),
                  sourceNodes=sum(n["status"] == "SOURCE" for n in report["nodes"]),
                  topologyMaterialsTexturesPreserved=True, outputBytes=artifact.stat().st_size,
                  offlineSeconds=time.monotonic()-started, acceptedPerformanceCreditMs=0)
    (output / "offline_receipt.json").write_text(json.dumps(report, indent=2)+"\n")
    base = {"schema": "solum.device_twin.hot_overlay/v1", "candidateId": "PREPARED_CURRENT_POSE_SURFACE_STREAM",
            "declaredVariable": "STATIC_CURRENT_POSE_STREAM_CAPABILITY_SUBSET_ONLY",
            "baseApkSha256": "AUTO_BIND_CANONICAL_APK_SHA256", "baseBuildId": "AUTO_BIND_CANONICAL_BUILD_ID",
            "javaClassGlobs": [], "assets": [], "nativeLibraries": [],
            "experimentClass": "", "experimentConfig": {"staticPreparedPoseAsset": True,
                "sourceStageSha256": report["sourceSha256"]}, "requireExperimentEffective": False,
            "scenario": {"id": "STATIC", "deltaSeconds": 0.0},
            "oracleOnly": True, "candidateContract": {"sceneEntityDelta": 0, "sceneRenderableDelta": 0}}
    # Current runner's Cloud readback ABI and existing mip-correct native must be
    # identical on both sides. Do not silently compare new Java with old APK JNI.
    base["sourceParityJavaClassGlobs"] = [
        "com/solum/engine/environment/p63/SolumFilamentEnvironmentAdapter*.class",
        "com/solum/engine/environment/p63/SolumAnalyticSkyRenderer*.class",
        "com/solum/engine/environment/p63/SolumAnalyticSkyResources*.class",
        "com/solum/engine/environment/p63/SolumCloudOccupancyMipChain*.class"]
    base["nativeLibraries"] = [{
        "source": "_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.caelion-r8-3d-upload-fix.stripped.so",
        "target": "libfilament-jni.so",
        "sha256": "7531a22f4c3fce5b2bed298af7e79f6eaf7696e167c9a996cb137f8bd886c7b4"}]
    base["assets"] = [{"source": str(artifact.resolve()),
                       "target": "private_premium/meadow/meadow_quinn_stage.glb", "sha256": report["outputSha256"]}]
    (output / "manifest.json").write_text(json.dumps(base, indent=2)+"\n")
    control = copy.deepcopy(base)
    control.update(candidateId="PREPARED_POSE_SOURCE_CONTROL",
                   declaredVariable="NONE_SOURCE_CLEAN_CURRENT_HARNESS_AND_NATIVE_PARITY",
                   assets=[], experimentConfig={})
    (output / "source_manifest.json").write_text(json.dumps(control, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args()
    build(args.source, args.output)
