#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
task_runtime=/root/.local/state/solum-codex/644af050bc09e8fe
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export SOLUM_VFX_PROOF_PHASE=imported_layer SOLUM_VFX_IMPORTED_LAYER=1
export SOLUM_VFX_IMPORTED_DEPTH_SUBUV=1 SOLUM_VFX_DIAGNOSTIC_PANIC=1
export SOLUM_VFX_RECORDED_ASSETS="$task_runtime/portal_aura_capture_result/playback_portal/staged"
export SOLUM_VFX_RECORDED_BINDING=59e87b4acce07edad0c5256e0d26d2da.binding.json
export SOLUM_VFX_NATIVE_LIBRARY=_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so
export SOLUM_VFX_RECORDED_EXPOSURE=NEUTRAL_DIAGNOSTIC SOLUM_VFX_RECORDED_VIEW_PROFILE=UE51_CONSTRUCTOR
export SOLUM_VFX_REVIEW_PNG_MIPS=1 SOLUM_VFX_REVIEW_FLOAT_MIPS=1
export SOLUM_VFX_STAGE=1 SOLUM_VFX_REVIEW_FLOOR_STYLE=GRAPHITE SOLUM_VFX_REVIEW_FLOOR_ONLY=1
export SOLUM_VFX_REVIEW_SCENE_LIGHT=1 SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5 SOLUM_VFX_REVIEW_BLOOM=ON
export SOLUM_VFX_REVIEW_FLOOR_Y=0
export SOLUM_VFX_REVIEW_GLTF_FIXTURE="$task_runtime/queen_trial/scene_fixture.json"
export SOLUM_VFX_PRESENTATION_CAMERA="$task_runtime/queen_trial/camera.json"
export SOLUM_VFX_PRESENTATION_TIME_OFFSET="${SOLUM_QUEEN_OFFSET:-14.5}"
export SOLUM_VFX_PRESENTATION_ORIGIN=0,1.12,-34
export SOLUM_VFX_CAPTURE_PORTRAIT=1 SOLUM_VFX_CAPTURE_REST_MS="${SOLUM_VFX_CAPTURE_REST_MS:-180}"
if [ "${SOLUM_QUEEN_MOVIE:-0}" = 1 ]; then
    export SOLUM_VFX_RECORDED_ASSETS="$task_runtime/queen_trial/staged"
    export SOLUM_VFX_RECORDED_BINDING=queen_movie.binding.json
    export SOLUM_VFX_PRESENTATION_SEQUENCE="$task_runtime/queen_trial/movie_sequence.json"
    export SOLUM_VFX_PRESENTATION_TIME_OFFSET=0
    unset SOLUM_VFX_PRESENTATION_ORIGIN
    export SOLUM_VFX_LAYER_RECEIPTS=0 SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS=0
fi
if [ "${SOLUM_QUEEN_VIDEO:-0}" = 1 ]; then
    unset SOLUM_VFX_RECORDED_SINGLE_FRAME
    export SOLUM_VFX_PRESENTATION_CAPTURE_SECONDS="${SOLUM_QUEEN_SECONDS:-3.0}"
    export SOLUM_VFX_RECORDED_CAPTURE_SIZE=1280
else
    export SOLUM_VFX_RECORDED_SINGLE_FRAME="${SOLUM_QUEEN_FRAMES:-1,90,152,181}"
    export SOLUM_VFX_RECORDED_CAPTURE_SIZE=512
fi
exec nice -n 10 bash tools/device_reality_lab/run_vfx_visual_proof.sh \
 /storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk \
 "${1:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/queen_camera_trial_stills}"
