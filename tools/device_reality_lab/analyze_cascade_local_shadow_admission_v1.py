#!/usr/bin/env python3
"""Close the cascade admission probe without crediting clock drift as savings."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics


def stats(values):
    values = sorted(values)
    def percentile(q):
        x = q * (len(values) - 1)
        lo = int(x)
        hi = min(lo + 1, len(values) - 1)
        return values[lo] + (values[hi] - values[lo]) * (x - lo)
    return {"count": len(values), **{
        "p" + str(q): percentile(q / 100) for q in (50, 95, 99)}} if values else None


def load_stage(path):
    data = json.loads((path / "termux_full_scene_metrics.json").read_text())
    records = data["gpuProfile"]["records"]
    cascades = defaultdict(list)
    frame_shadow = defaultdict(dict)
    for record in records:
        if record["owner"] == "SHADOWS" and record["kind"] == "pass":
            ordinal = str(record["passOrdinal"])
            cascades[ordinal].append(record["gpuNs"] / 1e6)
            frame_shadow[record["frameId"]][ordinal] = record["gpuNs"] / 1e6
    # Aggregate ONLY frames with both measured cascade passes; do not add independent medians.
    both = [sum(v.values()) for v in frame_shadow.values() if "10" in v and "11" in v]
    frame = [r["gpuNs"] / 1e6 for r in records if r["kind"] == "frame"]
    main = [r["gpuNs"] / 1e6 for r in records if r["kind"] == "pass"
            and r["view"] == "SOLUM_MainScene" and r["pass"] == "Color Pass (opaque)"]
    receipt = json.loads((path / "device_twin_overlay_receipt.json").read_text())
    return {"frameMs": stats(frame), "mainColorMs": stats(main),
            "shadowPairedSumMs": stats(both),
            "shadowByPassOrdinalMs": {k: stats(v) for k, v in cascades.items()},
            "execution": data["experimentReadback"],
            "nativeLibraries": receipt["nativeLibraries"],
            "contextHash": data["termuxFrameContextHash"],
            "fullScene": data["fullSceneTermux"], "realMali": data["termuxRealMali"],
            "backend": data["backend"], "contextMatch": data["frameContextMatch"],
            "imageSha256": hashlib.sha256((path / "termux_full_scene_source.png").read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    stages = {s: load_stage(args.root / s) for s in ("A0_SOURCE", "B_CANDIDATE", "A1_SOURCE")}
    a0, b, a1 = stages.values()
    drift = 100 * (a1["frameMs"]["p50"] / a0["frameMs"]["p50"] - 1)
    native = [s["execution"]["native"] for s in stages.values()]
    unchanged = all(n["commandsByCascade"][0] == native[0]["commandsByCascade"][0]
                    and n["trianglesByCascade"][0] == native[0]["trianglesByCascade"][0] for n in native)
    changed_pass = "11"
    cost = [s["shadowByPassOrdinalMs"][changed_pass]["p50"] for s in stages.values()]
    checks = {
        "sameContext": len({s["contextHash"] for s in stages.values()}) == 1,
        "physicalFullScene": all(s["fullScene"] and s["realMali"] and s["contextMatch"]
                                 and s["backend"] == "VULKAN" for s in stages.values()),
        "sameNative": a0["nativeLibraries"] == b["nativeLibraries"] == a1["nativeLibraries"],
        "identicalStaticImages": len({s["imageSha256"] for s in stages.values()}) == 1,
        "dominantCascadeCommandsAndTrianglesUnchanged": unchanged,
        "actualRemoval": native[1]["renderablesRemoved"] > 0,
    }
    verdict = "KILL_PROXY_REMOVAL_ONLY__DOMINANT_CASCADE_UNCHANGED" if (
        all(checks.values()) and max(cost[0], cost[2]) < 5.0) else "INCONCLUSIVE_INSPECT_CHECKS"
    report = {"schema": "solum.cascade_local_shadow_admission_closeout/v1", "verdict": verdict,
        "sourceDriftPercent": drift, "wholeFramePerformanceValid": abs(drift) <= 5,
        "acceptedSavingMs": 0, "changedCascadeOnlyMedianCostsMs": cost,
        "changedCascadePairedMedianSavingMs": statistics.mean((cost[0], cost[2])) - cost[1],
        "checks": checks, "stages": stages,
        "limitation": "STATIC only. Drift invalidates causal whole-frame gain. Counter removal affected cheap cascade only; no claim about other cameras or p95 benefit."}
    (args.root / "cascade_local_closeout.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = ["CASCADE_LOCAL_CONSERVATIVE_CASTER_ADMISSION_V1", "VERDICT=" + verdict,
             f"SOURCE_DRIFT_PERCENT={drift:.6f}", "ACCEPTED_SAVING_MS=0",
             "CHANGED_CASCADE_P50_A0_B_A1_MS=" + "/".join(f"{c:.6f}" for c in cost),
             "EXPENSIVE_CASCADE_WORK_UNCHANGED=" + str(unchanged),
             "STATIC_IMAGE_BYTE_IDENTITY=" + str(checks["identicalStaticImages"]),
             "NO_NEW_PHYSICAL_RUN=YES", report["limitation"]]
    (args.root / "cascade_local_closeout.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
