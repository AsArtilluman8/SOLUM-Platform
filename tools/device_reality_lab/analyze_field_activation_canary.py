#!/usr/bin/env python3
"""Fast causal gate for one matched Field-control / physical-canary pair."""
import argparse
import json
import struct
import zlib
from pathlib import Path

import numpy as np


def rgba_png(path: Path) -> np.ndarray:
    payload = path.read_bytes()
    if payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("PNG_SIGNATURE")
    offset = 8
    width = height = None
    compressed = bytearray()
    while offset < len(payload):
        size = struct.unpack(">I", payload[offset:offset + 4])[0]
        kind = payload[offset + 4:offset + 8]
        body = payload[offset + 8:offset + 8 + size]
        offset += 12 + size
        if kind == b"IHDR":
            width, height, depth, color, compression, filtering, interlace = struct.unpack(
                ">IIBBBBB", body)
            if (depth, color, compression, filtering, interlace) != (8, 6, 0, 0, 0):
                raise ValueError("PNG_FORMAT_NOT_RGBA8_NONINTERLACED")
        elif kind == b"IDAT":
            compressed.extend(body)
        elif kind == b"IEND":
            break
    if not width or not height:
        raise ValueError("PNG_IHDR_MISSING")
    raw = zlib.decompress(bytes(compressed))
    stride = width * 4
    out = np.empty((height, stride), dtype=np.uint8)
    previous = np.zeros(stride, dtype=np.uint8)
    cursor = 0
    for row in range(height):
        mode = raw[cursor]
        cursor += 1
        encoded = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=cursor).copy()
        cursor += stride
        decoded = np.empty(stride, dtype=np.uint8)
        for index in range(stride):
            left = int(decoded[index - 4]) if index >= 4 else 0
            up = int(previous[index])
            upper_left = int(previous[index - 4]) if index >= 4 else 0
            value = int(encoded[index])
            if mode == 1:
                value += left
            elif mode == 2:
                value += up
            elif mode == 3:
                value += (left + up) // 2
            elif mode == 4:
                predictor = left + up - upper_left
                pa, pb, pc = abs(predictor - left), abs(predictor - up), abs(predictor - upper_left)
                value += left if pa <= pb and pa <= pc else up if pb <= pc else upper_left
            elif mode != 0:
                raise ValueError("PNG_FILTER_" + str(mode))
            decoded[index] = value & 0xff
        out[row] = decoded
        previous = decoded
    return out.reshape(height, width, 4)


def experiment(root: Path) -> tuple[dict, Path]:
    metrics = json.loads((root / "termux_full_scene_metrics.json").read_text())
    return metrics["experimentReadback"], root / "termux_full_scene_source.png"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("control", type=Path)
    parser.add_argument("canary", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    control, control_png = experiment(args.control)
    canary, canary_png = experiment(args.canary)
    before = rgba_png(control_png).astype(np.int16)
    after = rgba_png(canary_png).astype(np.int16)
    if before.shape != after.shape:
        raise SystemExit("IMAGE_DIMENSIONS_MISMATCH")
    delta = np.abs(after[:, :, :3] - before[:, :, :3])
    per_pixel = delta.max(axis=2)
    canary_rgb = after[:, :, :3]
    magenta = ((canary_rgb[:, :, 0] >= 180)
        & (canary_rgb[:, :, 2] >= 180)
        & (canary_rgb[:, :, 1] * 2 < np.minimum(canary_rgb[:, :, 0], canary_rgb[:, :, 2])))
    keys = ("mainCommands", "shadowCommands", "sourceCommands", "alternateCommands",
        "candidateCommands", "emittedCommands", "candidatePrimitives", "emittedPrimitives")
    checks = {
        "sameTarget": control["canaryStableId"] == canary["canaryStableId"] != 0,
        "sameProjectedCoverage": control["canaryProjectedNdcCoverage"]
            == canary["canaryProjectedNdcCoverage"],
        "healthyPair": all(x["effective"] and x["healthy"] and not x["fallback"]
            for x in (control, canary)),
        "generationConverged": all(x["conductor"]["publishedGeneration"]
            == x["conductor"]["consumedGeneration"]
            == x["conductor"]["presentedGeneration"]
            == x["native"]["generation"] for x in (control, canary)),
        "fieldSelected": all(x["conductor"]["fieldWorkUnits"] == 1
            and x["native"]["alternateCommands"] == 1 for x in (control, canary)),
        "samePhysicalCommandAccounting": all(control["native"][key] == canary["native"][key]
            for key in keys),
        "controlMarkerOff": not control["physicalCanary"]["actual"],
        "canaryMarkerOn": canary["physicalCanary"]["actual"],
        "framebufferChanged": int(np.count_nonzero(per_pixel)) > 0,
        "visibleDiagnosticDelta": int(np.count_nonzero(per_pixel > 8)) >= 16,
    }
    result = {
        "schema": "solum.field_activation_canary_pair/v1",
        "checks": checks,
        "pass": all(checks.values()),
        "stableId": canary["canaryStableId"],
        "projectedNdcCoverage": canary["canaryProjectedNdcCoverage"],
        "changedPixels": int(np.count_nonzero(per_pixel)),
        "pixelsOver8U8": int(np.count_nonzero(per_pixel > 8)),
        "maxU8": int(per_pixel.max()),
        "maeU8": float(delta.mean()),
        "magentaPixels": int(np.count_nonzero(magenta)),
        "controlNative": {key: control["native"][key] for key in keys},
        "canaryNative": {key: canary["native"][key] for key in keys},
    }
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()
