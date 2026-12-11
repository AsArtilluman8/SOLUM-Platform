#!/usr/bin/env python3
"""Validate surface-cost evidence and retain the kernel-versus-scene boundary."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for path in args.inputs:
        payload = path.read_bytes()
        data = json.loads(payload)
        assert data["status"] == "PASS" and data["device"]["physicalMali"] is True, path
        proof = data["surfaceCacheProof"]
        assert proof["failedQualityCases"] == 0 and proof["fullScene"] is False, path
        assert len(proof["cases"]) == 24, path
        for case in proof["cases"]:
            pairs = case["rawPairs"]
            assert len(pairs) == 12
            assert case["nonfinite"] == 0 and case["maxRgbError"] == 0
            assert case["bitMismatchedRgbComponents"] == 0
            assert case["ordinaryFallbackSamples"] == 0
            assert case["forcedStaleMaxRgbError"] == 0
            assert case["forcedStaleFallbackSamples"] == case["forcedStaleExpected"]
            source = case["sourceMs"]["p50"]
            candidate = case["candidateTotalMs"]["p50"]
            positive = sum(b < a for a, b in pairs)
            rows.append({"evidence": str(path), "evidenceSha256": hashlib.sha256(payload).hexdigest(),
                "candidateMode": case.get("candidateMode", 18),
                "requestsPerSurface": case["requestsPerSurface"],
                "dirtyFraction": case["dirtySurfaceCount"] / case["surfaceCount"],
                "addressing": case["cameraAddressing"], "sourceMs": source,
                "candidateMs": candidate, "kernelSavingPercent": 100*(source-candidate)/source,
                "positivePairsOf12": positive, "pairedSavingMs": case["pairedSavingMs"],
                "initialBakeMs": case["initialBakeMs"],
                "cacheBytes": case["residentCacheBytes"],
                "currentFixtureRgb": "BIT_IDENTICAL",
                "status": "KERNEL_CONDITIONAL_VALUE" if positive == 12 else
                    "KERNEL_REJECT" if positive == 0 else "KERNEL_UNSTABLE",
                "productionGain": None})
    output = {"schema": "solum.surface_cache_cost_tournament/v1",
        "caseCount": len(rows), "scope": "PHYSICAL_MALI_COMPUTE_FIXTURE_ONLY",
        "productionAccepted": False, "sceneFpsGain": None, "eligibleMainColorMs": None,
        "allVerifiedRgbBitIdentical": True, "allVerifiedStaleFallbacksCorrect": True,
        "knownUnmeasured": ["actual scene sample-address locality and multiplicity",
            "continuous SOURCE material filtering/reconstruction error",
            "actual Main/Shadow replacement consumer", "CPU orchestration and residency management",
            "full PBR/current shadow/refraction/cloud scene parity", "sustained presented FPS"],
        "cases": rows}
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print("CASES=" + str(len(rows)))
    print("RGB_BIT_IDENTITY=PASS; STALE_FALLBACK=PASS; SCENE_FPS_GAIN=NOT_MEASURED")
    for row in rows:
        if row["dirtyFraction"] == 0 and row["requestsPerSurface"] == 4:
            print(row["candidateMode"], row["addressing"], row["sourceMs"], row["candidateMs"],
                  round(row["kernelSavingPercent"], 3), row["positivePairsOf12"], row["status"])


if __name__ == "__main__":
    main()
