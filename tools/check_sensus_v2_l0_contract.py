#!/usr/bin/env python3
"""Cheap static contract gate for the vegetation Main-pass subowner oracle."""

from pathlib import Path
import hashlib
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
PROFILE = ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/SolumPerformanceProbePackV1.java"
CAPTURE = ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/SolumOneTapPerformanceCapture.java"
RENDERER = ROOT / "apps/engine/src/main/java/com/solum/engine/render/vegetation/SolumPremiumGrassRenderer.java"
FRAME_VIEWER = ROOT / "apps/engine/src/main/java/com/solum/engine/render/SolumFilamentFrameViewer.java"
BUILD_GRADLE = ROOT / "apps/engine/build.gradle"
R25_VERSION = "1.71.4-ci-perf-r25-main-pass-order-v1"
R25_AAR = (ROOT / "third_party/filament-solum/maven/com/solum/filament/filament-android"
    / R25_VERSION / f"filament-android-{R25_VERSION}.aar")
R25_AAR_SHA256 = "7639adb450baf8249e858674a59c364f11a7cd675db2b1e11d7d6f0d8733e1b1"
R25_CLASSES_SHA256 = "fa6754e4e071bffaee07ea026238c64de4b24f043eadca9ebfc08d5feff72c25"
R25_JNI_SHA256 = "18b3254307b925d679685bd25bd1b9cc70ef69c88a0e08e58842dedc3ed571b7"


def require(text: str, token: str, owner: str) -> None:
    if token not in text:
        raise AssertionError(f"{owner}: missing {token}")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    activity = ACTIVITY.read_text(encoding="utf-8")
    profile = PROFILE.read_text(encoding="utf-8")
    capture = CAPTURE.read_text(encoding="utf-8")
    renderer = RENDERER.read_text(encoding="utf-8")
    frame_viewer = FRAME_VIEWER.read_text(encoding="utf-8")
    build_gradle = BUILD_GRADLE.read_text(encoding="utf-8")

    require(activity, R25_VERSION, "activity Filament identity")
    for artifact in ("filament-android", "gltfio-android", "filament-utils-android"):
        require(build_gradle, f"{artifact}:{R25_VERSION}", "app R25 dependency")
    if sha256(R25_AAR.read_bytes()) != R25_AAR_SHA256:
        raise AssertionError("R25 filament AAR hash mismatch")
    with ZipFile(R25_AAR) as archive:
        if sha256(archive.read("classes.jar")) != R25_CLASSES_SHA256:
            raise AssertionError("R25 classes.jar hash mismatch")
        if sha256(archive.read("jni/arm64-v8a/libfilament-jni.so")) != R25_JNI_SHA256:
            raise AssertionError("R25 JNI hash mismatch")

    plan = [
        "A0_TRUE_SOURCE",
        "V1_GRASS_ONLY",
        "V2_FLOWERS_ONLY",
        "V3_NO_VEGETATION",
        "A1_TRUE_SOURCE",
    ]
    positions = [profile.index(f'new Stage("{state}"') for state in plan]
    if positions != sorted(positions):
        raise AssertionError("profile: ceiling oracle state order changed")
    if activity.count('button("RUN CURRENT TEST")') != 1:
        raise AssertionError("activity: RUN CURRENT TEST must have exactly one button owner")

    for token in (
        'button("RUN CURRENT TEST")',
        '"/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/"',
        '"SOLUM_LATEST_DIAGNOSTICS.zip"',
        '"SOLUM_VEGETATION_MAINPASS_SUBOWNER_ORACLE_V1.txt"',
        'setSensusRenderEnabled(false, "vegetation_subowner_true_native_source")',
        'setCardinalStructureReuseEnabled(false)',
        'setMaterionTournamentMode("SOURCE")',
        'setMaterionFormaExactEnabled(false)',
        'shadowHistoryMode = ShadowHistoryMode.SOURCE',
        'setSensusWorldOptimizationEnabled(false)',
        'setCaelionCloudWorldStateEnabled(false)',
        'setMainPassFirstStrikeEnabled(false)',
        'setR25MainPassOrderingEnabled(false)',
        'setDiagnosticVisibility(',
        'controls.cloudsEnabled = stage.cloudEnabled',
        'setShadowingEnabled(shadowRequested)',
        'stage.optionalOwnersEnabled',
        'setProbeAssetGeometryVisible(stage.assetGeometryVisible)',
        'beginCeilingOracleBenchmarkIsolation(performanceProbePackFixedScale)',
        'getLastDynamicResolutionScale(',
        'STATE_SETTLE_TIMEOUT_',
        'SolumOneTapPerformanceCapture.SENSUS_L0_CAPTURE_MODE',
        '"00_SUMMARY.txt"',
        '"01_TEST_TRUTH.txt"',
        '"02_FEATURE_MATRIX.txt"',
        '"03_CEILING_DECISION.txt"',
        '"04_BUILD_TRUTH.txt"',
        '"raw/presented_frames.csv"',
        '"raw/gpu_passes.csv"',
        '"raw/owner_matrix.csv"',
        '"raw/diagnostic_self_cost.csv"',
        '"raw/execution_truth.txt"',
        'truth.put("REQUESTED_MODE", requestedNativeMode)',
        'truth.put("ACTUAL_MODE", actualNativeMode)',
        'truth.put("PRESENTED_MODE", presentedNativeMode)',
        'truth.put("ORACLE_VALID", valid ? "YES" : "NO")',
    ):
        require(activity, token, "activity")

    apply_start = activity.index("private boolean applyPerformanceProbePackStage(")
    apply_end = activity.index("private void advancePerformanceProbePack(", apply_start)
    apply = activity[apply_start:apply_end]
    source_close = apply.index(
        'setSensusRenderEnabled(false, "vegetation_subowner_true_native_source")')
    vegetation = apply.index("setDiagnosticVisibility(")
    cloud = apply.index("controls.cloudsEnabled = stage.cloudEnabled")
    if source_close >= vegetation or source_close >= cloud:
        raise AssertionError("activity: destructive owner applied before true SOURCE closure")
    if "stage.candidate" in apply:
        raise AssertionError("activity: old R25 candidate selection survived in oracle apply")

    for token in (
        '"solum.sensus_v2.vegetation_mainpass_subowner_oracle/v1"',
        'WARMUP_NANOS = 12_000_000_000L',
        'MEASUREMENT_NANOS = 32_000_000_000L',
        'MAX_SOURCE_DRIFT_PERCENT = 10.0',
        'ORACLE_ONLY=YES',
        'PRODUCTION_ACCEPTABLE=NO',
        'SOURCE_FPS=',
        'VEGETATION_TOTAL_BOUND_MS=',
        'GRASS_BOUND_MS=',
        'FLOWERS_BOUND_MS=',
        'MASKED_ALPHA_BOUND_MS=',
        'NEXT_CANDIDATE=',
        '"Color Pass (opaque)"',
        'optionalOwnersMatchRequested',
    ):
        require(profile, token, "profile")

    for token in (
        'public static final String SENSUS_L0_CAPTURE_MODE',
        'SENSUS_L0_CAPTURE_MODE.equals(captureMode)',
        'return SolumPerformanceProbePackV1.MIN_GPU_FRAME_SAMPLES',
    ):
        require(capture, token, "capture")
    for token in ('setDiagnosticVisibility(', 'isDiagnosticGrassVisible()',
            'isDiagnosticFlowersVisible()'):
        require(renderer, token, "vegetation oracle")
    for token in ('setProbeAssetGeometryVisible(boolean visible)',
            'isProbeAssetGeometryVisible()', 'scene.removeEntities(entities)'):
        require(frame_viewer, token, "renderer-floor oracle")
    for token in ('beginCeilingOracleTestOverrides(float fixedScale)',
            'ceilingOracleFixedMismatch(fixedScale)',
            'if (!preserveCurrentPipeline)'):
        require((ROOT / "apps/engine/src/main/java/com/solum/engine/render/FilamentRenderController.java")
            .read_text(encoding="utf-8"), token, "pipeline-preserving scale freeze")

    print("SENSUS_V2_VEGETATION_MAINPASS_SUBOWNER_ORACLE_V1_CONTRACT=PASS")
    print("STATES=" + ">".join(plan))
    print("R25_AAR_JNI_IDENTITY=PRESERVED")
    print("FILAMENT_BUILD_REQUIRED=NO")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"SENSUS_V2_L0_CONTRACT=FAIL owner=static_contract reason={error}", file=sys.stderr)
        raise SystemExit(1)
