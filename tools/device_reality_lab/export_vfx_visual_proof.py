#!/usr/bin/env python3
"""Package unmodified Mali captures; no synthetic effect rendering or retouching."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("--version", default="V4")
args = parser.parse_args()
sheet = Image.new("RGB", (512 * 3, 414), "#191e27")
draw = ImageDraw.Draw(sheet)
for column, (family, fps, key) in enumerate([
    ("smoke", 24, 36), ("lightning", 30, 6), ("summon", 24, 24)
]):
    files = sorted((args.root / (family + "_frames")).glob("frame_*.png"))
    if not files:
        raise RuntimeError("missing physical captures: " + family)
    frames = [Image.open(p).convert("RGB") for p in files]
    frames[0].save(args.root / (family + ".gif"), save_all=True,
                   append_images=frames[1:], duration=round(1000 / fps), loop=0)
    sheet.paste(frames[key], (column * 512, 30))
    draw.text((column * 512 + 12, 8), family.upper() + " - REAL MALI / NOT ACTIVITY", fill="white")
sheet.save(args.root / (args.version + "_SYSTEM_CAPABILITIES.png"))
print(args.root / (args.version + "_SYSTEM_CAPABILITIES.png"))
