#!/usr/bin/env python3
"""One Caelion P1 same-engine bracket. No modeled FPS or synthetic missing fields."""
import argparse
import collections
import json
import pathlib

import numpy as np

from analyze_device_twin_v3_aba import image_similarity


def stats(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "status": "UNAVAILABLE_NO_VALID_GPU_RECORDS"}
    return dict(n=len(a), mean=float(a.mean()),
                **{f"p{q}": float(np.percentile(a, q)) for q in (50, 95, 99)})


def timings(profile):
    buckets = collections.defaultdict(lambda: collections.defaultdict(float))
    shadow_counts = collections.Counter()
    for r in profile["records"]:
        kind, view, name = r["kind"], r["view"], r["pass"]
        key = None
        if kind == "frame":
            key = "FRAME"
        elif kind == "view":
            key = {"SOLUM_P63_10_CloudDensityTrace": "DENSITY",
                   "SOLUM_P63_10_CloudComposite": "LIGHTING",
                   "SOLUM_P63_10_CloudMotionDepthReconstruct": "RECONSTRUCT",
                   "SOLUM_MainScene": "MAIN_VIEW"}.get(view)
        elif kind == "pass" and view == "SOLUM_MainScene":
            if name == "Color Pass (opaque)":
                key = "MAIN_COLOR"
            elif name == "Shadow Pass":
                key = "SHADOW_SAMPLED_SUM"
                shadow_counts[r["frameId"]] += 1
        if key:
            buckets[key][r["frameId"]] += r["gpuNs"] / 1e6
    cloud_frames = set.intersection(*(set(buckets[k]) for k in
                                      ("DENSITY", "LIGHTING", "RECONSTRUCT")))
    buckets["CLOUD_TOTAL"] = {f: sum(buckets[k][f] for k in
                                    ("DENSITY", "LIGHTING", "RECONSTRUCT"))
                              for f in cloud_frames}
    return {"ownersMs": {k: stats(list(v.values())) for k, v in buckets.items()},
            "shadowPassesPerSampledFrame": dict(collections.Counter(shadow_counts.values())),
            "profileIntegrity": {k: profile.get(k) for k in
                                 ("status", "integrityStatus", "rejectedFrames",
                                  "pendingScopes", "droppedScopes", "errorScopes")}}


def different(a, b, path=""):
    if type(a) is not type(b):
        return [path]
    if isinstance(a, dict):
        return [p for k in sorted(a.keys() | b.keys())
                for p in different(a.get(k), b.get(k), path + "." + k)]
    return [] if a == b else [path]


def compare_raw(first, second):
    a, b = (np.fromfile(p, dtype="<f4").reshape(-1, 4) for p in (first, second))
    if a.shape != b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        return {"status": "INVALID_DIMENSIONS_OR_NONFINITE"}
    delta = np.abs(a.astype(np.float64) - b)
    return {"status": "AVAILABLE", "floatCount": int(a.size),
            "bitIdentical": first.read_bytes() == second.read_bytes(),
            "maeRgba": delta.mean(axis=0).tolist(),
            "maxAbsRgba": delta.max(axis=0).tolist(),
            "sourceMeanRgba": a.mean(axis=0, dtype=np.float64).tolist(),
            "candidateMeanRgba": b.mean(axis=0, dtype=np.float64).tolist(),
            "preview": image_similarity(first.with_suffix(".png"), second.with_suffix(".png"))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory", type=pathlib.Path)
    args = ap.parse_args()
    root = args.directory
    data = json.loads((root / "termux_full_scene_metrics.json").read_text())
    exp = data["experimentReadback"]
    proof = exp["sameProcessProof"]
    ids = ("A0_SOURCE", "B_CAELION_P1", "A1_SOURCE")
    stages = {k: timings(proof[k]["gpuProfile"]) for k in ids}
    centers = [(proof[k]["startNanos"] + proof[k]["endNanos"]) / 2 for k in ids]
    weight = (centers[1] - centers[0]) / (centers[2] - centers[0])
    a0, b, a1 = (stages[k]["ownersMs"] for k in ids)
    delta = {}
    for owner in a0.keys() & b.keys() & a1.keys():
        src = a0[owner]["p50"] * (1 - weight) + a1[owner]["p50"] * weight
        change = b[owner]["p50"] - src
        delta[owner] = dict(sourceInterpolatedP50=src, candidateP50=b[owner]["p50"],
                            deltaMs=change, deltaPercent=100 * change / src,
                            anchorDriftPercent=100 * (a1[owner]["p50"] / a0[owner]["p50"] - 1))
    parity = {k: different(proof[ids[0]]["inputsBefore"], proof[k][side])
              for k in ids for side in ("inputsAfter",)}
    within = {k: different(proof[k]["inputsBefore"], proof[k]["inputsAfter"]) for k in ids}
    buffers = {}
    for source, candidate in ((ids[0], ids[1]), (ids[2], ids[1]), (ids[0], ids[2])):
        buffers[source + "__" + candidate] = {
            p.stem: compare_raw(p, root / candidate / p.name)
            for p in sorted((root / source).glob("*.rgba32f"))}
    blocked = []
    expected = dict(requested=True, actual=True, effective=True, healthy=True,
                    worldBaseValid=True, fallback=False, fallbackReason="NONE",
                    duplicateExecution=0, sameProcessProofStatus="COMPLETE")
    blocked += ["RUNTIME_TRUTH_" + k for k, v in expected.items() if exp.get(k) != v]
    for k in ids:
        if parity[k] or within[k]:
            blocked.append("INPUT_PARITY_" + k)
        if proof[k]["executionReceipt"].get("duplicateExecution") != 0:
            blocked.append("CLOUD_SUBMISSION_CONTRACT_" + k)
        for side in ("ownerBefore", "ownerAfter"):
            for field in ("requested", "actual", "effective"):
                if proof[k][side].get(field) != (k == ids[1]):
                    blocked.append("MODE_HANDOFF_" + k + "_" + side + "_" + field)
    if abs(delta["FRAME"]["anchorDriftPercent"]) > 5:
        blocked.append("SOURCE_ANCHOR_DRIFT_GT_5_PERCENT")
    if any(len(v) != 3 or any(x.get("status") != "AVAILABLE" for x in v.values())
           for v in buffers.values()):
        blocked.append("DIRECT_CLOUD_BUFFER_EVIDENCE_INCOMPLETE")
    result = {"schema": "solum.caelion.p1_same_process_analysis/v1",
              "percentileMethod": "numpy linear; Shadow sum is only sampled passes, not inferred unsampled work",
              "sourceInterpolationWeightAtB": weight, "stages": stages, "deltas": delta,
              "parityDifferencesFromA0": parity, "withinWindowDifferences": within,
              "runtimeTruth": {k: exp.get(k) for k in
                               ("requested", "actual", "effective", "healthy", "worldBaseValid",
                                "fallback", "fallbackReason", "duplicateExecution", "sameProcessProofStatus")},
              "segmentTruth": {k: {field: proof[k][field] for field in
                                   ("ownerBefore", "ownerAfter", "executionReceipt", "cloudReadbackComplete")}
                               for k in ids},
              "fullSceneTruth": {k: data.get(k) for k in
                                 ("termuxRealMali", "backend", "nativeOverlayActive", "fullSceneTermux",
                                  "cloudsPresent", "udsCloudPathActive", "sourceImageReferenceValid",
                                  "cloudPresentationComplete", "cloudPassReadbackVerdict", "pssKb")},
              "directCloudBuffers": buffers,
              "captureValid": not blocked,
              "captureBlockedReasons": blocked,
              "performanceCreditAllowed": not blocked,
              "deltaStatus": "UNUSABLE_CAPTURE_INVALID" if blocked else "REQUIRES_QUALITY_AND_NOISE_REVIEW",
              "gpuFpsCapacity": 1000 / b["FRAME"]["p50"],
              "decision": "REQUIRES_EVIDENCE_REVIEW_NOT_AUTOMATIC_SSIM_PASS"}
    (root / "caelion_same_process_analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in
                      ("stages", "deltas", "runtimeTruth", "parityDifferencesFromA0", "withinWindowDifferences")}, indent=2))


if __name__ == "__main__":
    main()
