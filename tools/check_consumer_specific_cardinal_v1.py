#!/usr/bin/env python3
"""Bounded host / Java compile checks, never a physical or visual acceptance claim."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FORK = ROOT / "_work/filament_v1714_patchcheck"

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--java", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="solum-consumer-contract-") as tmp:
        binary = str(Path(tmp) / "contract")
        includes = ["filament/include", "filament/src", "libs/utils/include",
                    "libs/math/include", "third_party/robin-map/include"]
        subprocess.run(["clang++", "-std=c++17",
            *["-I" + str(FORK / d) for d in includes],
            str(ROOT / "tools/p63_tests/SolumCardinalNativeContractTest.cpp"),
            str(FORK / "filament/src/details/CardinalManager.cpp"), "-o", binary], check=True)
        subprocess.run([binary], check=True)
    print("CONSUMER_NATIVE_CONTRACT_HOST=PASS")
    if args.java:
        classes = ROOT / "apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes"
        # Reuse the existing annotation-only compile stubs; they are NOT runtime substitutes.
        stubs = ROOT / "_work/cardinal_v3_pack/stubs/androidx/annotation"
        subprocess.run(["javac", "-source", "8", "-target", "8", "-proc:none",
            "-bootclasspath", "/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar",
            "-cp", str(classes) + ":" + str(ROOT / "_work/cardinal_v3_pack/aar/classes.jar"),
            "-d", str(classes), str(stubs / "NonNull.java"), str(stubs / "IntRange.java"),
            str(FORK / "android/filament-android/src/main/java/com/google/android/filament/CardinalManager.java"),
            str(ROOT / "tools/device_reality_lab/probes/SolumDeviceTwinConsumerNecessityExperiment.java")],
            check=True)
        print("CONSUMER_JAVA_COMPILE=PASS")
    print("DEVICE_VISUAL_PROOF=NOT_RUN_BY_THIS_CHECK")

if __name__ == "__main__":
    main()
