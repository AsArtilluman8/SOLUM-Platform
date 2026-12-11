#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
solum_aura_root=/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_owner_adaptation_v1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export SOLUM_VFX_DIAGNOSTIC_PANIC=1 SOLUM_VFX_PROOF_PHASE=surface_function
export SOLUM_VFX_SURFACE_PACKAGE="$solum_aura_root/target_surface_aura"
export SOLUM_VFX_SURFACE_GLB="$SOLUM_VFX_SURFACE_PACKAGE/queen_only_source.glb"
export SOLUM_VFX_SURFACE_RESOURCES="$solum_aura_root/catalog_missing_program_materials/resources.json"
export SOLUM_VFX_NATIVE_LIBRARY=_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so
export SOLUM_VFX_STAGE=1 SOLUM_VFX_REVIEW_FLOOR_STYLE=GRAPHITE
export SOLUM_VFX_REVIEW_FLOOR_ONLY=1
export SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX=5 SOLUM_VFX_REVIEW_BLOOM=ON
exec nice -n 10 bash tools/device_reality_lab/run_vfx_visual_proof.sh \
 /storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk \
 /storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/target_surface_aura_v1
