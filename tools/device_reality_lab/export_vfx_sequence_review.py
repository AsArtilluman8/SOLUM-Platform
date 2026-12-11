#!/usr/bin/env python3
"""Export one real captured VFX sequence without interpolation or pixel retouching."""
import argparse
import json
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", type=Path, help="Directory containing frame_000.png ...")
    parser.add_argument("output", type=Path)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--label", default="SOLUM_VFX_REVIEW")
    args = parser.parse_args()

    frames = sorted(args.frames.glob("frame_*.png"))
    if not frames:
        raise SystemExit("NO_CAPTURE_FRAMES")
    for index, frame in enumerate(frames):
        if frame.name != f"frame_{index:03d}.png":
            raise SystemExit(f"NON_CONTIGUOUS_CAPTURE expected=frame_{index:03d}.png actual={frame.name}")
    if args.fps <= 0 or args.fps > 240:
        raise SystemExit("FPS_OUT_OF_RANGE")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(args.fps), "-i", str(args.frames / "frame_%03d.png"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(args.output),
    ], check=True)
    receipt = {
        "label": args.label,
        "capture": str(args.frames),
        "video": str(args.output),
        "frames": len(frames),
        "simulation_hz": args.fps,
        "interpolation": False,
        "retouching": False,
        "playback_fps_is_device_fps": False,
    }
    receipt_path = args.output.with_suffix(".json")
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
