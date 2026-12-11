#!/usr/bin/env python3
"""Encode real capture sequences, unchanged: no generated frames or retouching."""
import argparse
import json
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument("capture", type=Path)
p.add_argument("output", type=Path)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
effects = [("fire", 30, "Огонь"), ("sparks", 30, "Искры"),
           ("lightning", 30, "Молния"), ("impact", 30, "Удар и трещины"),
           ("smoke", 24, "Дым")]
parts = []
receipt = {"capture": str(a.capture), "interpolation": False,
           "retouching": False, "playback_fps_is_device_fps": False, "effects": []}
font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
for effect, fps, title in effects:
    frames = sorted((a.capture / (effect + "_frames")).glob("frame_*.png"))
    if not frames or any(f.name != f"frame_{i:03}.png" for i, f in enumerate(frames)):
        raise RuntimeError("missing/non-contiguous capture: " + effect)
    destination = a.output / (effect.upper() + "_V3.mp4")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(fps), "-i", str(a.capture / (effect+"_frames/frame_%03d.png")),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(destination)], check=True)
    parts.append(destination)
    receipt["effects"].append({"effect": effect, "frames": len(frames),
                               "simulation_hz": fps, "file": destination.name})
inputs = []
filters = []
for i, ((effect, fps, title), part) in enumerate(zip(effects, parts)):
    inputs += ["-i", str(part)]
    # Label outside the captured framebuffer; capture pixels remain ungraded.
    filters.append(f"[{i}:v]fps=30,settb=AVTB,setpts=PTS-STARTPTS,"
        f"pad=512:420:0:0:color=0x121821,drawtext=fontfile={font}:"
        f"text='{title} · SOLUM V3':fontsize=18:fontcolor=white:x=14:y=394[v{i}]")
filters.append("".join(f"[v{i}]" for i in range(len(parts)))
               + f"concat=n={len(parts)}:v=1:a=0[v]")
subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
    "-filter_complex", ";".join(filters), "-map", "[v]", "-c:v", "libx264",
    "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    str(a.output / "SOLUM_VFX_V3.mp4")], check=True)
(a.output / "VIDEO_RECEIPT.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n")
print(a.output / "SOLUM_VFX_V3.mp4")
