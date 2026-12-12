#!/usr/bin/env python3
"""Real-file proof for the internal PNG BGRA8 R/B convention of one UE version.

A tangent-space normal map stores Z (mostly ~1.0) in display blue and X/Y
(mostly ~0.5) in red/green.  UE keeps TSF_BGRA8 sources as an internal PNG
whose bytes are BGRA labelled as RGBA, so the *stored* PNG has the bright
channel in "red".  The decoder must swap it back.  This script exports the
given normal maps through the normal decoder path and requires:

* the package was saved by the expected engine version (default 5.3);
* the decoder applied an R/B transform (receipt present);
* in the decoded PNG, mean blue is high and red/green sit near the middle;
* in the stored PNG (before the swap) the bright channel is red.

If any check fails, the version entry in media.PNG_BGRA_SWAP_AUTHORITY is wrong.

    PYTHONPATH=src python3 scripts/verify_png_bgra_fixture.py --expect 5.3 \
        -o /tmp/bgra T_Splash_N.uasset T_Wood_N.uasset
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path


def _means(png: bytes) -> list[float]:
    from PIL import Image
    image = Image.open(io.BytesIO(png)).convert("RGBA")
    # Bounded sample: at most ~65k pixels, deterministic stride.
    width, height = image.size
    step = max(1, int((width * height / 65536) ** 0.5))
    pixels = [image.getpixel((x, y)) for y in range(0, height, step) for x in range(0, width, step)]
    return [sum(pixel[channel] for pixel in pixels) / len(pixels) for channel in range(4)]


def normal_map_verdict(decoded_means: list[float], stored_means: list[float]) -> list[str]:
    """Empty list = decoded PNG looks like a tangent-space normal map in RGB order."""
    red, green, blue = decoded_means[:3]
    problems = []
    if blue < 180:
        problems.append(f"decoded mean blue {blue:.1f} < 180 (Z is not in blue)")
    if abs(red - 128) > 48 or abs(green - 128) > 48:
        problems.append(f"decoded mean red/green {red:.1f}/{green:.1f} not near 128")
    if blue - red < 40:
        problems.append(f"decoded blue-red {blue - red:.1f} < 40")
    if stored_means[0] - stored_means[2] < 40:
        problems.append("stored PNG does not hold Z in red; the R/B swap would be wrong")
    return problems


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from ueassettool.compression import decompress_compressed_buffer
    from ueassettool.media import export_media
    from ueassettool.package import UnrealPackage

    parser = argparse.ArgumentParser()
    parser.add_argument("assets", nargs="+", help="BGRA8 PNG-source tangent-space normal maps")
    parser.add_argument("--expect", default="5.3", help="saved-by engine major.minor")
    parser.add_argument("-o", "--output-dir", required=True)
    args = parser.parse_args(argv)
    expect = tuple(int(part) for part in args.expect.split("."))
    out = Path(args.output_dir)
    report, failed = [], False
    for asset in map(Path, args.assets):
        entry: dict[str, object] = {"asset": str(asset)}
        with UnrealPackage(asset) as package:
            version = package.summary.saved_by_engine_version
            entry["saved_by"] = version.display if version else None
        problems: list[str] = []
        if not version or (version.major, version.minor) != expect:
            problems.append(f"saved_by {entry['saved_by']} != expected {args.expect}")
        try:
            result = export_media(asset, out / f"{asset.stem}.png", kind="texture")
            transform = result.get("source_transform") or {}
            entry["transform"] = transform.get("transform")
            decoded = Path(result["output"]["path"]).read_bytes()
            entry["decoded_means_rgba"] = [round(value, 1) for value in _means(decoded)]
            if not transform:
                problems.append("decoder applied no BGRA transform")
            else:
                bulk = result["bulk"]
                _, stored = decompress_compressed_buffer(
                    bulk["source_file"], bulk["compressed_buffer_offset"], max_output=32 * 1024 * 1024,
                )
                if hashlib.sha256(stored).hexdigest() != bulk["raw_sha256"]:
                    raise ValueError("stored PNG digest does not match export receipt")
                entry["stored_means_rgba"] = [round(value, 1) for value in _means(stored)]
                problems += normal_map_verdict(entry["decoded_means_rgba"], entry["stored_means_rgba"])
        except Exception as exc:  # noqa: BLE001 - reported
            problems.append(f"{type(exc).__name__}: {exc}")
        entry["problems"] = problems
        entry["status"] = "PASS" if not problems else "FAIL"
        failed |= bool(problems)
        report.append(entry)
    print(json.dumps({"expect": args.expect, "results": report}, indent=1))
    print("PNG_BGRA_FIXTURE=" + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
