#!/usr/bin/env python3
"""Matched stills only: measure visible highlight clipping; not HDR/FPS proof."""
import argparse
import json
from pathlib import Path

from PIL import Image

FRAMES = (0, 60, 119)
# Fixed 960x540 shoreline camera. GLINT covers the original sun streak.
# OCEAN_RIGHT also sees the shifted reflection in the sun-FX variant.
GLINT = (495, 255, 663, 480)
OCEAN_RIGHT = (665, 251, 932, 505)
SKY = (140, 16, 892, 194)


def metrics(path):
    with Image.open(path) as frame:
        if frame.size != (960, 540):
            raise ValueError(f"SUNSET_REVIEW_RESOLUTION_MISMATCH:{path}")
        texels = frame.convert("RGB")
        def rgb_pixels(crop):
            raw = texels.crop(crop).tobytes()
            return tuple(zip(raw[0::3], raw[1::3], raw[2::3]))

        glint, right, sky = rgb_pixels(GLINT), rgb_pixels(OCEAN_RIGHT), rgb_pixels(SKY)
    pct = lambda pixels, pred: round(100 * sum(pred(rgb) for rgb in pixels) / len(pixels), 3)
    return {
        "glint_near_white_pct": pct(glint, lambda rgb: min(rgb) >= 247),
        "glint_any_channel_near_clip_pct": pct(glint, lambda rgb: max(rgb) >= 253),
        "ocean_right_any_channel_near_clip_pct": pct(right, lambda rgb: max(rgb) >= 253),
        "sky_any_channel_near_clip_pct": pct(sky, lambda rgb: max(rgb) >= 253),
        "glint_mean_rgb": [round(sum(rgb[c] for rgb in glint) / len(glint), 2) for c in range(3)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("test", type=Path)
    args = parser.parse_args()
    results = {
        "glint_crop_xyxy": GLINT,
        "ocean_right_crop_xyxy": OCEAN_RIGHT,
        "sky_crop_xyxy": SKY,
        "limits": "Display RGB near-white/near-clip only. When Sun yaw changes, this compares composition; not an isolated exposure or HDR/quality/FPS test.",
        "frames": {
            i: {"source": metrics(args.source / f"frame_{i}.png"), "test": metrics(args.test / f"frame_{i}.png")}
            for i in FRAMES
        },
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
