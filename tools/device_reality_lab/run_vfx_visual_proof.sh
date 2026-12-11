#!/usr/bin/env bash
# Bounded existing-presenter overlay proof. No APK rebuild/install, no second renderer.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
OUTPUT="${2:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/vfx_core_v4}"
SDK="${ANDROID_SDK_ROOT:-/data/data/com.termux/files/home/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
FILAMENT_JAR="${SOLUM_VFX_FILAMENT_JAR:-$ROOT/_work/device_twin_java_prereq/filament/classes.jar}"
SCENE_JARS="$ROOT/_work/device_twin_java_prereq/gltfio/classes.jar:$ROOT/_work/device_twin_java_prereq/utils/classes.jar"
FORK="$ROOT/_work/filament_v1714_patchcheck"
NATIVE="${SOLUM_VFX_NATIVE_LIBRARY:-$FORK/out/cmake-filament-jni-arm64-v5/libfilament-jni.so}"
REFERENCE_INDEXED_MESH="${SOLUM_VFX_REFERENCE_INDEXED_MESH:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/SM_Slash_whirlwind_D.svxm2}"
REFERENCE_SLASH_PLANE_MESH="${SOLUM_VFX_REFERENCE_SLASH_PLANE_MESH:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/SM_slash_plane_01.svxm2}"
REFERENCE_SLASH_TEXTURE="${SOLUM_VFX_REFERENCE_SLASH_TEXTURE:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/reference_only/T_word_slash_002.png}"
REFERENCE_NOISE_TEXTURE="${SOLUM_VFX_REFERENCE_NOISE_TEXTURE:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/reference_only/T_tiling_noise_001.png}"
REFERENCE_NOISE8_TEXTURE="${SOLUM_VFX_REFERENCE_NOISE8_TEXTURE:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/reference_only/T_tiling_noise_008.png}"
REFERENCE_CURVE_DIRT_TEXTURE="${SOLUM_VFX_REFERENCE_CURVE_DIRT_TEXTURE:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/reference_only/T_curve_dirt.png}"
REFERENCE_DOT_SOFT_TEXTURE="${SOLUM_VFX_REFERENCE_DOT_SOFT_TEXTURE:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/converted/reference_only/T_dot_soft.png}"
CLASSES="$ROOT/apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes"
if [ -n "${SOLUM_VFX_RECORDED_ASSETS:-}" ]; then
    # Offline capture clock comes from recorded states, not wall time. Rest
    # between completed readbacks without dropping particles or source steps.
    export SOLUM_VFX_CAPTURE_REST_MS="${SOLUM_VFX_CAPTURE_REST_MS:-100}"
    # This is a finite recorded diagnostic, not normal scene telemetry. Its
    # independent audit needs downstream receipts, not only visible pixels.
    export SOLUM_VFX_LAYER_RECEIPTS="${SOLUM_VFX_LAYER_RECEIPTS:-1}"
    export SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS="${SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS:-1}"
    # Frozen catalogue comparison uses unit exposure, unlike photographic
    # defaults. An omitted receiver light must not silently become 70000 lux
    # and clip the entire SOURCE background white (catalogue v4/v5 failure).
    # Explicit experimental light choices remain explicit and recorded.
    if [ "${SOLUM_VFX_RECORDED_EXPOSURE:-}" = "NEUTRAL_DIAGNOSTIC" ] \
            && [ -z "${SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX+x}" ]; then
        export SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5
        printf 'RECORDED_NEUTRAL_LIGHT_DEFAULT=5 OWNER=RecordedProofProfile NOT_AUTHOR_SCENE_PARITY=1\n'
    fi
fi
test -s "$APK"
test -s "$ANDROID_JAR"
test -s "$FILAMENT_JAR"
test -d "$CLASSES" # Existing app dependency prerequisites, NOT an APK build request.
VFX_FORK_SOURCES=()
if [[ ! "${SOLUM_VFX_FORK_API:-0}" =~ ^[01]$ ]]; then
    printf 'OWNER=proof-runner REASON_CODE=FORK_API_MODE_INVALID EXPECTED=0_OR_1 ACTION_TAKEN=STOP_BEFORE_COMPILE\n' >&2
    exit 2
fi
# Preset proofs also compile the canonical backend, which calls accepted fork
# View APIs. Requesting that compile API is independent of imported-layer mode.
if [ "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = "1" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "surface_function" ] || [ "${SOLUM_VFX_FORK_API:-0}" = "1" ]; then
    if [ "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = "1" ] && [ "${SOLUM_VFX_PROOF_PHASE:-all}" != "surface_function" ]; then
        test "${SOLUM_VFX_IMPORTED_LAYER:-0}" = "1"
    fi
    test -s "$NATIVE"
    # Recorded source shaders consume accepted fork JNI beyond the old depth
    # hook. Validate the ACTUAL selected binary before compile/asset packing.
    # Do not silently swap a library or disable source distortion on mismatch.
    if [ -n "${SOLUM_VFX_RECORDED_ASSETS:-}" ]; then
        TASK_NATIVE_SYMBOLS=$(readelf --dyn-syms --wide "$NATIVE")
        TASK_REQUIRED_SYMBOLS=(Java_com_google_android_filament_View_nSetSolumSourceDistortion)
        if [ -n "${SOLUM_VFX_RECORDED_VIEW_PROFILE:-}" ]; then
            TASK_REQUIRED_SYMBOLS+=(Java_com_google_android_filament_SolumSourceViewColorGrading_nCreate)
        fi
        if [ "${SOLUM_VFX_DIAGNOSTIC_PANIC:-0}" = "1" ]; then
            TASK_REQUIRED_SYMBOLS+=(Java_com_google_android_filament_SolumVfxDiagnosticPanic_nInstallReceipt)
        fi
        for TASK_SYMBOL in "${TASK_REQUIRED_SYMBOLS[@]}"; do
            if ! rg -q -F "$TASK_SYMBOL" <<< "$TASK_NATIVE_SYMBOLS"; then
                printf 'OWNER=proof-runner REASON_CODE=NATIVE_JNI_CONTRACT_MISMATCH INPUT_STATE=%s EXPECTED=%s ACTUAL=SYMBOL_ABSENT ACTION_TAKEN=STOP_BEFORE_COMPILE\n' "$NATIVE" "$TASK_SYMBOL" >&2
                exit 2
            fi
        done
        unset TASK_NATIVE_SYMBOLS
    fi
    VFX_FORK_SOURCES=(tools/device_reality_lab/probes/androidx_annotations/*.java
        "$FORK/android/filament-android/src/main/java/com/google/android/filament/View.java"
        "$FORK/android/filament-android/src/main/java/com/google/android/filament/MaterialInstance.java")
fi
if [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "whirlwind" ]; then
    test -s "$REFERENCE_INDEXED_MESH"
    test -s "$REFERENCE_SLASH_PLANE_MESH"
    test -s "$REFERENCE_SLASH_TEXTURE"
    test -s "$REFERENCE_NOISE_TEXTURE"
    test -s "$REFERENCE_NOISE8_TEXTURE"
    test -s "$REFERENCE_CURVE_DIRT_TEXTURE"
    test -s "$REFERENCE_DOT_SOFT_TEXTURE"
fi
mkdir -p "$OUTPUT"
sha256sum \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBackend.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxBackend.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxIndexedMeshBatch.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxMeshFacing.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSourceRibbonProfile.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSourceRibbonBuffers.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecordedSource.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSystem.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumNiagaraRandom.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRibbonMath.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecipe.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSpacePose.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSourceRendererOrder.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSpaceBindings.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntimeState.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxDispatchResult.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxWorldEffectInbox.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxResourceCatalog.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSceneQuery.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecipeCompiler.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxHeroResources.java \
    apps/engine/src/main/java/com/solum/engine/environment/p63/SolumLandscapeVfxSceneQuery.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxMeshTemplate.java \
    apps/engine/src/main/materials/solum_vfx_hero_energy_v1.mat \
    apps/engine/src/main/materials/solum_vfx_smoke_v1.mat \
    apps/engine/src/main/materials/solum_vfx_lit_smoke_v1.mat \
    apps/engine/src/main/materials/solum_vfx_decal_v1.mat \
    tools/device_reality_lab/probes/vfx_review_floor.mat \
    tools/device_reality_lab/probes/vfx_review_origin_sphere.mat \
    tools/build_solum_vfx_hero_assets.py \
    tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java \
    tools/device_reality_lab/probes/SolumVfxPresentationCamera.java \
    tools/device_reality_lab/probes/SolumReelEncoder.java \
    tools/device_reality_lab/probes/SolumReelRecorder.java \
    tools/device_reality_lab/probes/SolumReelRawRecorder.java \
    tools/device_reality_lab/probes/SolumVfxPresentationSequence.java \
    tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.java \
    tools/device_reality_lab/probes/SolumVfxDiagnosticLight.java \
    tools/device_reality_lab/probes/SolumVfxMaterialContractFixture.java \
    tools/device_reality_lab/probes/SolumVfxImportedMaterialProof.java \
    tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java \
    tools/device_reality_lab/probes/SolumVfxRecordedComponentProof.java \
    tools/device_reality_lab/probes/SolumSourceViewColorGrading.java \
    tools/device_reality_lab/probes/SolumSourceViewColorGrading.cpp \
    tools/device_reality_lab/probes/SolumSourceFilmToneMapper.h \
    tools/device_reality_lab/stage_imported_vfx_layer.py \
    tools/device_reality_lab/stage_recorded_vfx_materials.py \
    tools/device_reality_lab/package_recorded_vfx_overlay.py \
    tools/ue_asset_tool/src/ueassettool/semantic_adapter.py \
    tools/ue_asset_tool/src/ueassettool/birth_program.py \
    tools/ue_asset_tool/src/ueassettool/module_eval.py \
    tools/device_reality_lab/build_imported_material_wip.py \
    tools/device_reality_lab/build_imported_material_wip_bundle.py \
    tools/device_reality_lab/finalize_vfx_visual_proof.sh \
    tools/device_reality_lab/run_vfx_visual_proof.sh \
    > "$OUTPUT/proof_source.sha256"
printf '%s\n' \
    "PHASE=${SOLUM_VFX_PROOF_PHASE:-all}" \
    "MEADOW_TIME=${SOLUM_VFX_MEADOW_TIME:-NONE}" \
    "MEADOW_CLOCK=${SOLUM_VFX_MEADOW_CLOCK:-DAY_NIGHT_DEFAULT}" \
    "APK=$APK" \
    "OUTPUT=$OUTPUT" \
    "NATIVE_LIBRARY=$NATIVE" \
    "LAYER_RECEIPTS=${SOLUM_VFX_LAYER_RECEIPTS:-0}" \
    "GEOMETRY_TRACE_FRAMES=${SOLUM_VFX_GEOMETRY_TRACE_FRAMES:-}" \
    "RECORDED_SINGLE_FRAME=${SOLUM_VFX_RECORDED_SINGLE_FRAME:-}" \
    "RECORDED_BINDING=${SOLUM_VFX_RECORDED_BINDING:-binding.json}" \
    "CAPTURE_REST_MS=${SOLUM_VFX_CAPTURE_REST_MS:-0}" \
    "RECORDED_CAPTURE_SIZE=${SOLUM_VFX_RECORDED_CAPTURE_SIZE:-512}" \
    "CAPTURE_PORTRAIT=${SOLUM_VFX_CAPTURE_PORTRAIT:-0}" \
    "PRESENTATION_CAMERA=${SOLUM_VFX_PRESENTATION_CAMERA:-SOURCE}" \
    "RECORDED_EXPOSURE=${SOLUM_VFX_RECORDED_EXPOSURE:-}" \
    "RECORDED_VIEW_PROFILE=${SOLUM_VFX_RECORDED_VIEW_PROFILE:-}" \
    "TEXTURE_DECODE_RECEIPTS=${SOLUM_VFX_TEXTURE_DECODE_RECEIPTS:-0}" \
    "REVIEW_PNG_MIPS=${SOLUM_VFX_REVIEW_PNG_MIPS:-0}" \
    "REVIEW_FLOAT_MIPS=${SOLUM_VFX_REVIEW_FLOAT_MIPS:-0}" \
    "REVIEW_SCENE_LIGHT=${SOLUM_VFX_REVIEW_SCENE_LIGHT:-0}" \
    "REVIEW_FLOOR_ONLY=${SOLUM_VFX_REVIEW_FLOOR_ONLY:-0}" \
    "REVIEW_FLOOR_STYLE=${SOLUM_VFX_REVIEW_FLOOR_STYLE:-LEGACY}" \
    "REVIEW_SCENE_LIGHT_LUX=${SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX:-70000}" \
    "SCENE_LIGHT_AUDIT=${SOLUM_VFX_SCENE_LIGHT_AUDIT:-0}" \
    "RECORDED_LAYER_AUDIT=${SOLUM_VFX_RECORDED_LAYER_AUDIT:-0}" \
    "RECORDED_LAYER_FILTERS=${SOLUM_VFX_RECORDED_LAYER_FILTERS:-}" \
    "RECORDED_COMPONENTS=${SOLUM_VFX_RECORDED_COMPONENTS:-AUTO_SOURCE_MANIFEST}" \
    "NATIVE_MATERIAL_RECEIPTS=${SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS:-0}" \
    "DIAGNOSTIC_PANIC=${SOLUM_VFX_DIAGNOSTIC_PANIC:-0}" \
    "BACKEND=FILAMENT_VULKAN_DEVICE_LOCAL" \
    > "$OUTPUT/proof_command.txt"
TEMP_ROOT="$(mktemp -d /tmp/solum-vfx-visual.XXXXXX)"
if [ -n "${SOLUM_VFX_PRESENTATION_CAMERA:-}" ]; then
    sha256sum "$SOLUM_VFX_PRESENTATION_CAMERA" >> "$OUTPUT/proof_source.sha256"
fi
cleanup_vfx_temp() {
    find "$TEMP_ROOT" -depth -delete
    printf 'VFX_PROOF_TEMP_REMOVED=%s\n' "$TEMP_ROOT"
}
trap cleanup_vfx_temp EXIT
mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/lib"
cd "$ROOT"
if [ -n "${SOLUM_VFX_RECORDED_ASSETS:-}" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "component_resources" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "source_deactivation" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "surface_function" ]; then
    # Resource/lifetime proof uses unchanged prepared assets, not artistic re-cooking.
    test -s apps/engine/src/main/assets/env/p63/vfx/hero/solum_vfx_hero_energy_v1.filamat
else
python3 tools/test_solum_vfx_hero_contract.py
for NAME in solum_vfx_smoke_v1 solum_vfx_lit_smoke_v1 solum_vfx_hero_energy_v1 solum_vfx_decal_v1; do
    "$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc" -p mobile -a all -S \
        -o "apps/engine/src/main/assets/env/p63/vfx/hero/$NAME.filamat" \
        "apps/engine/src/main/materials/$NAME.mat"
done
"$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc" -p mobile -a all -S \
    -o apps/engine/src/main/assets/env/p63/vfx/hero/vfx_review_floor.filamat \
    tools/device_reality_lab/probes/vfx_review_floor.mat
"$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc" -p mobile -a all -S \
    -o apps/engine/src/main/assets/env/p63/vfx/hero/vfx_review_origin_sphere.filamat \
    tools/device_reality_lab/probes/vfx_review_origin_sphere.mat
python3 tools/build_solum_vfx_hero_assets.py
fi
# All mutable VFX owners are explicit inputs below. Meadow presentation uses
# the accepted compiled scene dependencies, not an unrelated Editor rebuild.
TASK_REEL_CACHE_HIT=MISS
TASK_REEL_PREP_HIT=MISS
if [ -n "${SOLUM_REEL_DEX_CACHE:-}" ]; then
    # Opt-in recording probe only. Both SOURCE and Reel use the same cache.
    test -n "${SOLUM_REEL_PROBE_FRAMES:-}"
    TASK_REEL_CACHE_KEY=$(python3 tools/device_reality_lab/reel_compile_cache.py key \
        apps/engine/src/main/java/com/solum/engine/vfx/*.java \
        apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java \
        apps/engine/src/main/java/com/solum/engine/environment/p63/SolumLandscapeVfxSceneQuery.java \
        tools/device_reality_lab/probes/*.java "${VFX_FORK_SOURCES[@]}" \
        "$ANDROID_JAR" "$FILAMENT_JAR" "$CLASSES" "$APK" \
        "$ROOT/_work/device_twin_java_prereq/gltfio/classes.jar" \
        "$ROOT/_work/device_twin_java_prereq/utils/classes.jar" \
        "$SDK/build-tools/35.0.0/lib/d8.jar" "$SDK/build-tools/35.0.0/d8" \
        tools/device_reality_lab/run_vfx_visual_proof.sh \
        tools/device_reality_lab/reel_compile_cache.py)
    TASK_REEL_CACHE_HIT=$(python3 tools/device_reality_lab/reel_compile_cache.py load \
        "$SOLUM_REEL_DEX_CACHE" "$TASK_REEL_CACHE_KEY" "$TEMP_ROOT/overlay.zip")
    printf 'REEL_DEX_CACHE=%s KEY=%s\n' "$TASK_REEL_CACHE_HIT" "$TASK_REEL_CACHE_KEY" \
        | tee -a "$OUTPUT/proof_command.txt"
fi
if [ -n "${SOLUM_REEL_PREPARATION_CACHE:-}" ]; then
    test -n "${TASK_REEL_CACHE_KEY:-}"
    test "${SOLUM_VFX_PROOF_PHASE:-}" = imported_layer
    test "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = 1
    test "${SOLUM_VFX_IMPORTED_WIP:-0}" = 0
    test -n "${SOLUM_VFX_RECORDED_ASSETS:-}"
    test -z "${SOLUM_VFX_NATIVE_FACING_LIBRARY:-}"
    test "${SOLUM_VFX_IMPORTED_VISIBILITY_PROBE:-0}" = 0
    test "${SOLUM_VFX_REVIEW_FLOOR_STYLE:-}" = GRAPHITE
    TASK_REEL_RESOURCE_KEY=$(python3 tools/device_reality_lab/reel_compile_cache.py key \
        "$NATIVE" \
        apps/engine/src/main/assets/env/p63/vfx/hero \
        tools/device_reality_lab/probes/vfx_review_floor.mat \
        _work/toolchains/filament_1_71_4_arm/filament/bin/matc \
        "$SOLUM_VFX_RECORDED_ASSETS" \
        tools/device_reality_lab/package_recorded_vfx_overlay.py)
    TASK_REEL_PREP_KEY=$(printf '%s\n%s\n' "$TASK_REEL_CACHE_KEY" "$TASK_REEL_RESOURCE_KEY" | sha256sum | cut -d' ' -f1)
    TASK_REEL_PREP_HIT=$(python3 tools/device_reality_lab/reel_compile_cache.py load \
        "$SOLUM_REEL_PREPARATION_CACHE" "$TASK_REEL_PREP_KEY" "$TEMP_ROOT/prepared.zip")
    printf 'REEL_PREPARATION_CACHE=%s KEY=%s\n' "$TASK_REEL_PREP_HIT" "$TASK_REEL_PREP_KEY" \
        | tee -a "$OUTPUT/proof_command.txt"
    if [ "$TASK_REEL_PREP_HIT" = HIT ]; then
        # Only our sealed bundle into our fresh owned mktemp; dex cache may
        # already have installed the identical overlay. Never prompt on resume.
        unzip -oq "$TEMP_ROOT/prepared.zip" -d "$TEMP_ROOT"
        cp "$TEMP_ROOT/capture_overlay_receipt.json" "$OUTPUT/capture_overlay_receipt.json"
        cp "$SOLUM_VFX_RECORDED_ASSETS/assets/env/p63/vfx/imported_layer/${SOLUM_VFX_RECORDED_BINDING:-binding.json}" \
            "$OUTPUT/imported_layer_binding.json"
        sha256sum "$NATIVE" "$FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
            >> "$OUTPUT/proof_source.sha256"
    fi
fi
if [ "$TASK_REEL_PREP_HIT" != HIT ]; then
if [ "$TASK_REEL_CACHE_HIT" != HIT ]; then
javac -J-Xmx384m -source 8 -target 8 -proc:none \
    -sourcepath '' -cp "$ANDROID_JAR:$FILAMENT_JAR:$SCENE_JARS:$CLASSES" \
    -d "$TEMP_ROOT/classes" "${VFX_FORK_SOURCES[@]}" \
    apps/engine/src/main/java/com/solum/engine/vfx/*.java \
    apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java \
    apps/engine/src/main/java/com/solum/engine/environment/p63/SolumLandscapeVfxSceneQuery.java \
    tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java \
    tools/device_reality_lab/probes/SolumVfxSurfaceFunctionProof.java \
    tools/device_reality_lab/probes/SolumReelEncoder.java \
    tools/device_reality_lab/probes/SolumReelRecorder.java \
    tools/device_reality_lab/probes/SolumReelRawRecorder.java \
    tools/device_reality_lab/probes/SolumVfxReviewGltfFixture.java \
    tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.java \
    tools/device_reality_lab/probes/SolumVfxImportedMaterialProof.java \
    tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java \
    tools/device_reality_lab/probes/SolumVfxRecordedComponentProof.java \
    tools/device_reality_lab/probes/SolumVfxDiagnosticLight.java \
    tools/device_reality_lab/probes/SolumVfxPresentationCamera.java \
    tools/device_reality_lab/probes/SolumVfxPresentationSequence.java \
    tools/device_reality_lab/probes/SolumSourceViewColorGrading.java \
    tools/device_reality_lab/probes/SolumVfxMaterialContractFixture.java
jar cf "$TEMP_ROOT/classes.jar" -C "$TEMP_ROOT/classes" .
"$SDK/build-tools/35.0.0/d8" -JXmx384M --release --min-api 26 --lib "$ANDROID_JAR" \
    --output "$TEMP_ROOT/overlay.zip" "$TEMP_ROOT/classes.jar"
if [ -n "${SOLUM_REEL_DEX_CACHE:-}" ]; then
    python3 tools/device_reality_lab/reel_compile_cache.py store \
        "$SOLUM_REEL_DEX_CACHE" "$TASK_REEL_CACHE_KEY" "$TEMP_ROOT/overlay.zip"
fi
fi
if [ "${SOLUM_REEL_PREPARE_ONLY:-0}" = 1 ] && [ -z "${SOLUM_REEL_PREPARATION_CACHE:-}" ]; then
    test -n "${SOLUM_REEL_DEX_CACHE:-}"
    printf 'REEL_PREPARE=DEX_CACHE_READY DEVICE_RENDER=NOT_STARTED\n'
    exit 0
fi
if [ "${SOLUM_VFX_REVIEW_FLOOR_STYLE:-LEGACY}" = "GRAPHITE" ]; then
    # Compile only the changed diagnostic receiver, not the VFX material set.
    "$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc" -p mobile -a all -S \
        -o apps/engine/src/main/assets/env/p63/vfx/hero/vfx_review_floor.filamat \
        tools/device_reality_lab/probes/vfx_review_floor.mat
fi
(cd apps/engine/src/main && zip -qr "$TEMP_ROOT/assets.zip" assets/env/p63/vfx/hero)
if [ "${SOLUM_VFX_IMPORTED_LAYER:-0}" = "1" ]; then
    test "${SOLUM_VFX_PROOF_PHASE:-all}" = "imported_layer"
    IMPORT_ROOT="${SOLUM_VFX_IMPORT_ROOT:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj}"
    IMPORT_PIPELINE="${SOLUM_VFX_IMPORT_PIPELINE_DIR:-$IMPORT_ROOT/import_pipeline}"
    LAYER_OWNER_ARGS=()
    if [ -n "${SOLUM_VFX_LAYER_OWNERS:-}" ]; then
        LAYER_OWNER_ARGS=(--owners "$SOLUM_VFX_LAYER_OWNERS")
    elif [ -n "${SOLUM_VFX_LAYER_OWNER:-}" ]; then
        LAYER_OWNER_ARGS=(--owner "$SOLUM_VFX_LAYER_OWNER")
    elif [ "${SOLUM_VFX_AUTO_BINDABLE_DIAGNOSTIC:-0}" = "1" ]; then
        LAYER_OWNER_ARGS=(--auto-bindable-diagnostic)
    fi
    if [ "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = "1" ]; then
        LAYER_OWNER_ARGS+=(--depth-subuv)
    fi
    if [ "${SOLUM_VFX_LINKED_TUBE_DIAGNOSTIC:-0}" = "1" ]; then
        LAYER_OWNER_ARGS+=(--linked-tube-diagnostic)
    fi
    if [ -n "${SOLUM_VFX_IMPORTED_ACTOR_PLAN:-}" ]; then
        LAYER_OWNER_ARGS+=(--actor-plan "$SOLUM_VFX_IMPORTED_ACTOR_PLAN")
    fi
    if [ -n "${SOLUM_VFX_IMPORTED_SKILL_BLUEPRINT:-}" ]; then
        LAYER_OWNER_ARGS+=(--skill-blueprint "$SOLUM_VFX_IMPORTED_SKILL_BLUEPRINT")
    fi
    if [ -n "${SOLUM_VFX_IMPORTED_ACTOR_BLUEPRINT:-}" ]; then
        LAYER_OWNER_ARGS+=(--actor-blueprint "$SOLUM_VFX_IMPORTED_ACTOR_BLUEPRINT")
    fi
    if [ -n "${SOLUM_VFX_REPLAY_DIAGNOSTIC:-}" ]; then
        LAYER_OWNER_ARGS+=(--replay-diagnostic "$SOLUM_VFX_REPLAY_DIAGNOSTIC")
        sha256sum "$SOLUM_VFX_REPLAY_DIAGNOSTIC" >> "$OUTPUT/proof_source.sha256"
        printf '%s\n' "REPLAY=ARCHIVED_DIAGNOSTIC_NOT_CURRENT_TRANSLATION" \
            "REPLAY_MANIFEST=$SOLUM_VFX_REPLAY_DIAGNOSTIC" >> "$OUTPUT/proof_command.txt"
    fi
    if [ -n "${SOLUM_VFX_REPLAY_LAYER_UPDATES:-}" ]; then
        LAYER_OWNER_ARGS+=(--replay-layer-updates "$SOLUM_VFX_REPLAY_LAYER_UPDATES")
        sha256sum "$SOLUM_VFX_REPLAY_LAYER_UPDATES" >> "$OUTPUT/proof_source.sha256"
        printf '%s\n' "REPLAY_LAYER_UPDATES=$SOLUM_VFX_REPLAY_LAYER_UPDATES" \
            >> "$OUTPUT/proof_command.txt"
    fi
    if [ -n "${SOLUM_VFX_RECORDED_ASSETS:-}" ]; then
        TASK_RECORDED_BINDING="${SOLUM_VFX_RECORDED_BINDING:-binding.json}"
        if [[ ! "$TASK_RECORDED_BINDING" =~ ^[A-Za-z0-9_.-]+\.json$ ]] || [[ "$TASK_RECORDED_BINDING" == *..* ]]; then
            printf 'OWNER=proof-runner REASON_CODE=RECORDED_BINDING_FILE_NAME_INVALID EXPECTED=ONE_JSON_FILENAME ACTUAL=REJECTED ACTION_TAKEN=STOP_BEFORE_NATIVE\n' >&2
            exit 2
        fi
        test -s "$SOLUM_VFX_RECORDED_ASSETS/assets/env/p63/vfx/imported_layer/$TASK_RECORDED_BINDING"
        TASK_CATALOG_RECEIPT="$SOLUM_VFX_RECORDED_ASSETS/catalog_staging_receipt.json"
        if [ -s "$TASK_CATALOG_RECEIPT" ]; then
            TASK_BINDING_EXPECTED=$(jq -r --arg name "$TASK_RECORDED_BINDING" \
                '[.rows[]|select(.binding_file==$name and .status=="STAGED_NOT_EXECUTED")]|if length==1 then .[0].binding_sha256 else empty end' "$TASK_CATALOG_RECEIPT")
            TASK_BINDING_ACTUAL=$(sha256sum "$SOLUM_VFX_RECORDED_ASSETS/assets/env/p63/vfx/imported_layer/$TASK_RECORDED_BINDING" | cut -d' ' -f1)
            if [ -z "$TASK_BINDING_EXPECTED" ] || [ "$TASK_BINDING_EXPECTED" != "$TASK_BINDING_ACTUAL" ]; then
                printf 'OWNER=proof-runner REASON_CODE=CATALOG_STAGING_BINDING_NOT_ADMITTED EXPECTED=CURRENT_VERIFIED_STAGING ACTUAL=MISSING_OR_STALE ACTION_TAKEN=STOP_BEFORE_NATIVE\n' >&2
                exit 2
            fi
            sha256sum "$TASK_CATALOG_RECEIPT" >> "$OUTPUT/proof_source.sha256"
        fi
        python3 tools/device_reality_lab/package_recorded_vfx_overlay.py \
            --root "$SOLUM_VFX_RECORDED_ASSETS" \
            --binding "$SOLUM_VFX_RECORDED_ASSETS/assets/env/p63/vfx/imported_layer/$TASK_RECORDED_BINDING" \
            --zip "$TEMP_ROOT/assets.zip" --receipt "$OUTPUT/capture_overlay_receipt.json"
        cp "$SOLUM_VFX_RECORDED_ASSETS/assets/env/p63/vfx/imported_layer/$TASK_RECORDED_BINDING" "$OUTPUT/imported_layer_binding.json"
    else
    PYTHONPATH="$ROOT/tools/ue_asset_tool/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 tools/device_reality_lab/stage_imported_vfx_layer.py \
        --bindings "$IMPORT_PIPELINE/runtime_bindings.json" \
        --renderers "$IMPORT_PIPELINE/active_renderers.json" \
        --motion "$IMPORT_PIPELINE/motion_bindings.json" \
        --mesh-directory "${SOLUM_VFX_IMPORTED_MESH_DIR:-$IMPORT_ROOT}" \
        --output "$TEMP_ROOT/imported_layer" "${LAYER_OWNER_ARGS[@]}"
    cp "$TEMP_ROOT/imported_layer/assets/env/p63/vfx/imported_layer/binding.json" \
        "$OUTPUT/imported_layer_binding.json"
    (cd "$TEMP_ROOT/imported_layer" && zip -qr "$TEMP_ROOT/assets.zip" assets)
    fi
    if [ "${SOLUM_VFX_IMPORTED_VISIBILITY_PROBE:-0}" = "1" ]; then
        test "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = "1"
        mkdir -p "$TEMP_ROOT/visibility/assets/env/p63/vfx/imported_layer"
        "$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc" \
            -p mobile -a all -S \
            -o "$TEMP_ROOT/visibility/assets/env/p63/vfx/imported_layer/visibility_probe.filamat" \
            tools/device_reality_lab/probes/vfx_imported_visibility_probe.mat
        (cd "$TEMP_ROOT/visibility" && zip -qr "$TEMP_ROOT/assets.zip" assets)
        sha256sum tools/device_reality_lab/probes/vfx_imported_visibility_probe.mat \
            >> "$OUTPUT/proof_source.sha256"
    fi
fi
if [ "${SOLUM_VFX_IMPORTED_WIP:-0}" = "1" ]; then
    test "${SOLUM_VFX_PROOF_PHASE:-all}" = "whirlwind"
    if [ -n "${SOLUM_VFX_WIP_STAGED_ROOT:-}" ]; then
        test -s "$SOLUM_VFX_WIP_STAGED_ROOT/assets/env/p63/vfx/hero/imported_wip/manifest.json"
        cp "$SOLUM_VFX_WIP_STAGED_ROOT/assets/env/p63/vfx/hero/imported_wip/manifest.json" \
            "$OUTPUT/imported_material_wip.json"
        (cd "$SOLUM_VFX_WIP_STAGED_ROOT" && zip -qr "$TEMP_ROOT/assets.zip" assets)
    else
    DONOR_ROOT="/storage/emulated/0/Download/SOLUM_VFX_DONORS"
    WIP_ASSETS="$TEMP_ROOT/imported/assets/env/p63/vfx/hero/imported_wip"
    python3 tools/device_reality_lab/build_imported_material_wip.py \
        "$DONOR_ROOT/translated/warrior/whirlwind/import_pipeline/kernels.json" \
        --instance MI_Shockwave_Fire_b.material.json \
        --resources "$DONOR_ROOT/converted/reference_only" \
        --layers whirlwind_fire_a whirlwind_fire_b --blend add \
        --motion-bindings \
            "$DONOR_ROOT/translated/warrior/whirlwind/import_pipeline/motion_bindings.json" \
        --niagara-system \
            "$DONOR_ROOT/translated/warrior/whirlwind/PS_BarBar_WhirlWind_Fire.niagara.summary.json" \
        --asset-prefix env/p63/vfx/hero/imported_wip/fire \
        --output "$WIP_ASSETS/fire"
    python3 tools/device_reality_lab/build_imported_material_wip.py \
        "$DONOR_ROOT/translated/warrior/whirlwind/import_pipeline/kernels.json" \
        --instance MI_Slash_Sword_Black.material.json \
        --resources "$DONOR_ROOT/converted/reference_only" \
        --layers whirlwind_dark --blend transparent \
        --motion-bindings \
            "$DONOR_ROOT/translated/warrior/whirlwind/import_pipeline/motion_bindings.json" \
        --niagara-system \
            "$DONOR_ROOT/translated/warrior/whirlwind/PS_BarBar_WhirlWind_Fire.niagara.summary.json" \
        --motion-layers whirlwind_dark whirlwind_fire_a whirlwind_fire_b whirlwind_sparks \
        --asset-prefix env/p63/vfx/hero/imported_wip/dark \
        --output "$WIP_ASSETS/dark"
    python3 tools/device_reality_lab/build_imported_material_wip_bundle.py \
        --output "$WIP_ASSETS/manifest.json" \
        "$WIP_ASSETS/fire/manifest.json" "$WIP_ASSETS/dark/manifest.json"
    mkdir -p "$TEMP_ROOT/imported/assets/env/p63/vfx/hero/reference_only"
    cp "$DONOR_ROOT/converted/SM_Slash_whirlwind_D.svxm3" \
        "$TEMP_ROOT/imported/assets/env/p63/vfx/hero/reference_only/SM_Slash_whirlwind_D.svxm3"
    cp "$WIP_ASSETS/manifest.json" "$OUTPUT/imported_material_wip.json"
    cp "$WIP_ASSETS/fire/manifest.json" "$OUTPUT/imported_material_fire_wip.json"
    cp "$WIP_ASSETS/dark/manifest.json" "$OUTPUT/imported_material_dark_wip.json"
    (cd "$TEMP_ROOT/imported" && zip -qr "$TEMP_ROOT/assets.zip" assets)
    fi
fi
if [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "whirlwind" ]; then
    mkdir -p "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only"
    cp "$REFERENCE_INDEXED_MESH" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/SM_Slash_whirlwind_D.svxm2"
    cp "$REFERENCE_SLASH_PLANE_MESH" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/SM_slash_plane_01.svxm2"
    cp "$REFERENCE_SLASH_TEXTURE" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/T_word_slash_002.png"
    cp "$REFERENCE_NOISE_TEXTURE" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/T_tiling_noise_001.png"
    cp "$REFERENCE_NOISE8_TEXTURE" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/T_tiling_noise_008.png"
    cp "$REFERENCE_CURVE_DIRT_TEXTURE" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/T_curve_dirt.png"
    cp "$REFERENCE_DOT_SOFT_TEXTURE" \
        "$TEMP_ROOT/reference_assets/assets/env/p63/vfx/hero/reference_only/T_dot_soft.png"
    (cd "$TEMP_ROOT/reference_assets" && zip -qr "$TEMP_ROOT/assets.zip" \
        assets/env/p63/vfx/hero/reference_only)
fi
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP_ROOT/lib"
if [ -n "${SOLUM_VFX_NATIVE_FACING_LIBRARY:-}" ]; then
    test -f "$SOLUM_VFX_NATIVE_FACING_LIBRARY"
    TASK_FACING_SYMBOLS=$(readelf --dyn-syms --wide "$SOLUM_VFX_NATIVE_FACING_LIBRARY")
    if ! rg -q -F 'Java_com_solum_engine_vfx_SolumVfxMeshFacing_nCameraPosition' <<< "$TASK_FACING_SYMBOLS"; then
        printf 'OWNER=proof-runner REASON_CODE=CAMERA_POSITION_JNI_SYMBOL_MISSING ACTION_TAKEN=STOP_BEFORE_CAPTURE\n' >&2
        exit 2
    fi
    unset TASK_FACING_SYMBOLS
    cp "$SOLUM_VFX_NATIVE_FACING_LIBRARY" "$TEMP_ROOT/lib/libsolum-vfx-facing.so"
    sha256sum "$SOLUM_VFX_NATIVE_FACING_LIBRARY" >> "$OUTPUT/proof_source.sha256"
fi
if [ "${SOLUM_VFX_IMPORTED_DEPTH_SUBUV:-0}" = "1" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "surface_function" ] || [ "${SOLUM_VFX_FORK_API:-0}" = "1" ]; then
    cp "$NATIVE" "$TEMP_ROOT/lib/libfilament-jni.so"
    sha256sum "$NATIVE" \
        "$FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
        >> "$OUTPUT/proof_source.sha256"
fi
if [ -n "${SOLUM_REEL_PREPARATION_CACHE:-}" ]; then
    cp "$OUTPUT/capture_overlay_receipt.json" "$TEMP_ROOT/capture_overlay_receipt.json"
    (cd "$TEMP_ROOT" && zip -q -0 -r prepared.zip overlay.zip assets.zip lib capture_overlay_receipt.json)
    python3 tools/device_reality_lab/reel_compile_cache.py store \
        "$SOLUM_REEL_PREPARATION_CACHE" "$TASK_REEL_PREP_KEY" "$TEMP_ROOT/prepared.zip"
fi
fi
if [ "${SOLUM_REEL_PREPARE_ONLY:-0}" = 1 ]; then
    printf 'REEL_PREPARE=CAPTURE_BUNDLE_READY DEVICE_RENDER=NOT_STARTED\n'
    exit 0
fi
sha256sum "$APK" "$TEMP_ROOT/overlay.zip" "$TEMP_ROOT/assets.zip" > "$OUTPUT/proof_identity.sha256"
if [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "whirlwind" ]; then
    sha256sum "$REFERENCE_INDEXED_MESH" "$REFERENCE_SLASH_PLANE_MESH" \
        "$REFERENCE_SLASH_TEXTURE" "$REFERENCE_NOISE_TEXTURE" \
        "$REFERENCE_NOISE8_TEXTURE" "$REFERENCE_CURVE_DIRT_TEXTURE" \
        "$REFERENCE_DOT_SOFT_TEXTURE" \
        >> "$OUTPUT/proof_identity.sha256"
fi
APP_PROCESS_VM_ARGS=()
if [ -n "${SOLUM_VFX_RECORDED_ASSETS:-}" ] || [ "${SOLUM_VFX_PROOF_PHASE:-all}" = "surface_function" ]; then
    # Full recorded geometry + original atlases, not an APK/default-heap claim.
    # Preserve texture/population fidelity and disclose the bounded proof heap.
    APP_PROCESS_VM_ARGS=(-Xmx512m -XX:HeapGrowthLimit=512m)
    printf 'RECORDED_PROOF_MAX_JAVA_HEAP_MIB=512\n' | tee -a "$OUTPUT/proof_command.txt"
fi
if [ -n "${SOLUM_VFX_NATIVE_FACING_LIBRARY:-}" ]; then
    APP_PROCESS_VM_ARGS+=("-Djava.library.path=$TEMP_ROOT/lib:/system/lib64:/vendor/lib64")
fi
# Persist before launching: an Android kill of the entire Termux process tree
# can prevent the final receipt writer from running. Missing finalization must
# not be mistaken for a successful capture or a proven Java/native failure.
printf '{"OWNER":"VfxProofProcess","REASON_CODE":"EXECUTION_NOT_FINALIZED","INPUT_STATE":"RECORDED_OR_PRESET_PROOF","EXPECTED":"FINAL_PROCESS_RECEIPT","ACTUAL":null,"STATUS":"IN_PROGRESS","CAPTURE_COMPLETE":0,"ACTION_TAKEN":"CHECK_PROCESS_AND_LOG_BEFORE_RETRY"}\n' \
    > "$OUTPUT/process_exit_receipt.json"
set +e
CLASSPATH="$TEMP_ROOT/overlay.zip:$APK" \
LD_LIBRARY_PATH="$TEMP_ROOT/lib:/system/lib64:/vendor/lib64" \
    /system/bin/app_process "${APP_PROCESS_VM_ARGS[@]}" /system/bin com.solum.engine.vfx.SolumVfxCoreV3VisualProof \
    "$APK" "$OUTPUT" "$TEMP_ROOT/assets.zip" 2>&1 | tee "$OUTPUT/device.log" >/dev/null
TASK_PROCESS_STATUSES=("${PIPESTATUS[@]}")
set -e
TASK_CLEANUP_STAGE=$(awk '/^VFX_CLEANUP_STAGE=/{sub(/^VFX_CLEANUP_STAGE=/, ""); stage=$0} END {print stage}' "$OUTPUT/device.log")
TASK_CAPTURE_COMPLETE=0
if rg -q '^VFX_VISUAL_CAPTURE_COMPLETE=YES' "$OUTPUT/device.log"; then TASK_CAPTURE_COMPLETE=1; fi
printf '{"OWNER":"VfxProofProcess","REASON_CODE":"PROCESS_EXIT","INPUT_STATE":"RECORDED_OR_PRESET_PROOF","EXPECTED":0,"ACTUAL":%s,"LOG_EXIT":%s,"LAST_CLEANUP_STAGE":"%s","CAPTURE_COMPLETE":%s,"ACTION_TAKEN":"PRESERVE_LOG_AND_RECEIPT"}\n' \
    "${TASK_PROCESS_STATUSES[0]}" "${TASK_PROCESS_STATUSES[1]}" "$TASK_CLEANUP_STAGE" "$TASK_CAPTURE_COMPLETE" \
    > "$OUTPUT/process_exit_receipt.json"
printf 'VFX_PROOF_PROCESS_EXIT=%s CAPTURE_COMPLETE=%s LAST_CLEANUP_STAGE=%s\n' \
    "${TASK_PROCESS_STATUSES[0]}" "$TASK_CAPTURE_COMPLETE" "$TASK_CLEANUP_STAGE"
if (( TASK_PROCESS_STATUSES[0] != 0 || TASK_PROCESS_STATUSES[1] != 0 )); then
    tail -n 12 "$OUTPUT/device.log" >&2
    TASK_FAILURE_EXIT="${TASK_PROCESS_STATUSES[0]}"
    if (( TASK_FAILURE_EXIT == 0 )); then TASK_FAILURE_EXIT="${TASK_PROCESS_STATUSES[1]}"; fi
    exit "$TASK_FAILURE_EXIT"
fi
if [ "${SOLUM_VFX_PROOF_PHASE:-all}" != "component_resources" ] && [ "${SOLUM_VFX_PROOF_PHASE:-all}" != "source_deactivation" ] && [ -z "${SOLUM_VFX_RECORDED_SINGLE_FRAME:-}" ] && [ "${SOLUM_VFX_STREAM_ENCODE:-0}" != 1 ]; then
    bash tools/device_reality_lab/finalize_vfx_visual_proof.sh "$OUTPUT"
fi
# Do not infer visual acceptance or GPU timing from capture completion.
