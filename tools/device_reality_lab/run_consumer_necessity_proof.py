#!/usr/bin/env python3
"""One existing DeviceTwin launch; binds artifact hashes, no APK/build or test catalogue."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["SOURCE", "SCOPED_SKIP", "GLOBAL_SKIP", "CAMERA_RETURN"])
    p.add_argument("--ordinal", type=int, default=-1)
    p.add_argument("--nearest-edge", action="store_true",
                   help="SOURCE only: choose one other existing off-camera caster nearest the viewport")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fixture", type=Path,
                   help="One explicit existing caster/receiver camera fixture; identical in every arm")
    args = p.parse_args()
    if args.mode != "SOURCE" and args.ordinal < 0 and not args.fixture:
        p.error("bind candidateOrdinal from the SOURCE receipt before testing another mode")
    if args.nearest_edge and args.mode != "SOURCE":
        p.error("nearest-edge is discovery only; subsequent arms bind the returned ordinal")
    apk = Path("/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / "termux_full_scene_metrics.json").exists():
        raise SystemExit("REFUSE_OVERWRITE_COMPLETED_PROOF")
    manifest = json.loads((ROOT / "tools/device_reality_lab/device_twin_consumer_necessity_manifest.json").read_text())
    manifest["baseApkSha256"] = digest(apk)
    with zipfile.ZipFile(apk) as archive:
        manifest["baseBuildId"] = json.loads(archive.read("assets/solum_build_identity.json"))["buildId"]
    for lib in manifest["nativeLibraries"]:
        lib["sha256"] = digest(ROOT / lib["source"])
    manifest["experimentConfig"] = dict(mode=args.mode, candidateOrdinal=args.ordinal,
                                      selectNearestEdge=args.nearest_edge)
    if args.fixture:
        manifest["experimentConfig"]["cameraReceiverFixture"] = json.loads(args.fixture.read_text())
        manifest["experimentConfig"]["cameraReceiverFixtureSha256"] = digest(args.fixture)
    manifest_path = output / "bound_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    env = os.environ.copy()
    for key in ("SOLUM_MAIN_TRACE_CAPTURE", "SOLUM_MAIN_TRACE_DIR", "SOLUM_LATE_LIGHTING",
                "SOLUM_PROGRAM_PROBE_DIR", "SOLUM_PROGRAM_PROBE_RECEIPT"):
        env.pop(key, None)
    env.update(SOLUM_DEVICE_TWIN_USE_COMPILED_OVERLAY="1", SOLUM_DEVICE_TWIN_WARMUP_FRAMES="24",
               SOLUM_DEVICE_TWIN_MEASURED_FRAMES="40")
    command = ["bash", str(ROOT / "tools/device_reality_lab/run_device_twin_v2_full_scene.sh"),
        str(apk), "/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_twin_frame_context.json",
        str(output), str(manifest_path), "CANDIDATE", "CONSUMER_" + args.mode]
    # CANDIDATE launcher label loads the SAME native for SOURCE as well. Only mode differs.
    with (output / "launch.log").open("w") as log:
        done = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    print("CONSUMER_PROOF_EXIT=" + str(done.returncode), flush=True)
    print("LOG=" + str(output / "launch.log"), flush=True)
    result = output / "termux_full_scene_metrics.json"
    if result.exists():
        data = json.loads(result.read_text())
        print(json.dumps({k: v for k, v in data.items() if "experiment" in k.lower()}, indent=2))
    raise SystemExit(done.returncode)

if __name__ == "__main__":
    main()
