#!/usr/bin/env bash
# Existing Filament proof, portrait shot transport only; no APK/native rebuild.
set -euo pipefail
task_root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$task_root"
export SOLUM_VFX_PROOF_PHASE=imported_layer SOLUM_VFX_IMPORTED_LAYER=1 SOLUM_VFX_IMPORTED_DEPTH_SUBUV=1
export SOLUM_VFX_RECORDED_ASSETS="${4:-/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_owner_adaptation_v1/catalog_render_assets}"
export SOLUM_VFX_RECORDED_BINDING="${1:?BINDING_FILENAME_REQUIRED}"
export SOLUM_VFX_PRESENTATION_CAMERA="${2:?SHOT_JSON_REQUIRED}"
export SOLUM_VFX_NATIVE_LIBRARY="${SOLUM_VFX_NATIVE_LIBRARY:-$task_root/_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so}"
export SOLUM_VFX_RECORDED_EXPOSURE=NEUTRAL_DIAGNOSTIC SOLUM_VFX_RECORDED_VIEW_PROFILE=UE51_CONSTRUCTOR
export SOLUM_VFX_REVIEW_PNG_MIPS=1 SOLUM_VFX_REVIEW_FLOAT_MIPS=1 SOLUM_VFX_REVIEW_SCENE_LIGHT=0
export SOLUM_VFX_STAGE=1 SOLUM_VFX_REVIEW_FLOOR_ONLY=1 SOLUM_VFX_REVIEW_FLOOR_STYLE=GRAPHITE
export SOLUM_VFX_KEEP_FRAMES=0 SOLUM_VFX_CAPTURE_REST_MS="${SOLUM_VFX_CAPTURE_REST_MS:-150}"
export SOLUM_VFX_RECORDED_CAPTURE_SIZE=1280 SOLUM_VFX_CAPTURE_PORTRAIT=1
bash tools/device_reality_lab/run_vfx_visual_proof.sh \
    /storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk "${3:?OUTPUT_REQUIRED}"
