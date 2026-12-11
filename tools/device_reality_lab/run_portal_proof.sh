#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
solum_runtime=/root/.local/state/solum-codex/644af050bc09e8fe
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export SOLUM_VFX_PROOF_PHASE=imported_layer SOLUM_VFX_IMPORTED_LAYER=1
export SOLUM_VFX_IMPORTED_DEPTH_SUBUV=1 SOLUM_VFX_DIAGNOSTIC_PANIC=1
export SOLUM_VFX_RECORDED_ASSETS="$solum_runtime/portal_aura_capture_result/playback_portal/staged"
export SOLUM_VFX_RECORDED_BINDING=59e87b4acce07edad0c5256e0d26d2da.binding.json
export SOLUM_VFX_NATIVE_LIBRARY=_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so
export SOLUM_VFX_RECORDED_EXPOSURE=NEUTRAL_DIAGNOSTIC
export SOLUM_VFX_RECORDED_VIEW_PROFILE=UE51_CONSTRUCTOR
export SOLUM_VFX_REVIEW_PNG_MIPS=1 SOLUM_VFX_REVIEW_FLOAT_MIPS=1
export SOLUM_VFX_STAGE=1 SOLUM_VFX_REVIEW_FLOOR_STYLE=GRAPHITE SOLUM_VFX_REVIEW_FLOOR_ONLY=1
export SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5 SOLUM_VFX_REVIEW_BLOOM=ON
export SOLUM_VFX_REVIEW_FLOOR_Y=-1.19
export SOLUM_VFX_REVIEW_GLTF_FIXTURE="$solum_runtime/portal_aura_capture_result/playback_portal/door_frame_fixture.json"
export SOLUM_VFX_PRESENTATION_CAMERA="$solum_runtime/portal_aura_capture_result/playback_portal/diagnostic_camera.json"
export SOLUM_VFX_RECORDED_CAPTURE_SIZE=512 SOLUM_VFX_CAPTURE_REST_MS=150
if [ "${SOLUM_PORTAL_VIDEO:-0}" = 1 ]; then
    unset SOLUM_VFX_RECORDED_SINGLE_FRAME
else
    export SOLUM_VFX_RECORDED_SINGLE_FRAME="${SOLUM_PORTAL_FRAMES:-60,180,300}"
fi
exec nice -n 10 bash tools/device_reality_lab/run_vfx_visual_proof.sh \
 /storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk \
 /storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/portal_current
