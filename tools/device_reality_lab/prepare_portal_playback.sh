#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
solum_runtime=/root/.local/state/solum-codex/644af050bc09e8fe
solum_adapt="$solum_runtime/ue_runtime_owner_adaptation_v1"
solum_capture="$solum_runtime/portal_aura_capture_result"
export PYTHONPATH=tools/ue_asset_tool/src:tools/device_reality_lab OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
exec nice -n 10 python3 tools/device_reality_lab/prepare_selected_recorded_vfx.py \
 --readiness "$solum_adapt/all50_recorded_readiness.json" \
 --collection "$solum_capture/catalog_trace_collection_receipt.json" \
 --packets "$solum_capture/packets" --folder 59e87b4acce07edad0c5256e0d26d2da \
 --reconciliation "$solum_runtime/SOLUM_VFX_RENDERER_CONSUMER_RECONCILIATION.json" \
 --resources "$solum_adapt/catalog_portal_materials/resources.json" \
 --kernels "$solum_adapt/catalog_portal_materials/loaded_editor/source_material_kernels.json" \
 --programs "$solum_adapt/catalog_portal_materials/loaded_editor/programs/material_preparation.json" \
 --sprite-settings "$solum_runtime/ue_owner_render_resource_v4_result/sprite_global_settings.json" \
 --resource-root "$solum_adapt" --output "$solum_capture/playback_portal" \
 --matc _work/toolchains/filament_1_71_4_arm/filament/bin/matc
